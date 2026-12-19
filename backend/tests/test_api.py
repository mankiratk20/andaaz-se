"""End-to-end API tests for Andaaz Se FastAPI backend."""

from __future__ import annotations

import io
import time
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app
from app.utils.validators import validate_recipe_json

client = TestClient(app)


def test_health_and_system_status():
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["effective_mode"] in ("local", "aws")
    assert "services" in data
    assert "bedrock" in data["services"]
    assert "strands_agents" in data["services"]


def test_upload_image_and_serve():
    # Create a tiny valid PNG header + bytes
    png_bytes = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc```\x00\x00"
        b"\x00\x04\x00\x01\xf6\x178U\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    resp = client.post(
        "/api/upload",
        data={"media_type": "image"},
        files={"file": ("ingredients.png", io.BytesIO(png_bytes), "image/png")},
    )
    assert resp.status_code == 201
    uploaded = resp.json()
    assert uploaded["media_type"] == "image"
    assert uploaded["media_url"].startswith("/api/media/images/")

    # Serve back safely
    media_resp = client.get(uploaded["media_url"])
    assert media_resp.status_code == 200
    assert media_resp.content == png_bytes


def test_upload_rejects_unsupported_extension():
    resp = client.post(
        "/api/upload",
        data={"media_type": "image"},
        files={"file": ("malware.exe", io.BytesIO(b"MZ"), "application/octet-stream")},
    )
    assert resp.status_code == 415


def test_ingredient_recognition_and_confirmation_flow():
    resp = client.post(
        "/api/ingredients/analyze",
        data={"source_type": "sample", "use_sample_image": "true", "context_hint": "Halwa tray"},
    )
    assert resp.status_code == 200
    analysis = resp.json()
    analysis_id = analysis["analysis_id"]
    assert len(analysis["ingredients"]) >= 5

    # Verify uncertainty guardrails: uncertain item carries explicit label
    uncertain_items = [i for i in analysis["ingredients"] if i["confidence"] == "low"]
    assert uncertain_items
    assert uncertain_items[0]["uncertain_label"] == "Uncertain — please confirm"

    # Confirm and edit ingredients
    edited = analysis["ingredients"][:2]
    edited[0]["confirmed"] = True
    edited[0]["estimated_quantity"] = "500 g (user confirmed)"
    edited[0]["needs_confirmation"] = False
    edited.append(
        {
            "id": "ing_manual_1",
            "name": "Pistachios",
            "regional_name": "Pista",
            "category": "Dry fruit",
            "confidence": "high",
            "confidence_score": 1.0,
            "estimated_quantity": "2 tbsp",
            "unit": "tbsp",
            "visual_description": "Manually added by cook",
            "form": "raw",
            "needs_confirmation": False,
            "confirmed": True,
        }
    )

    put_resp = client.put(
        f"/api/ingredients/{analysis_id}",
        json={"ingredients": edited, "notes": ["Confirmed by family cook"]},
    )
    assert put_resp.status_code == 200
    updated = put_resp.json()
    assert len(updated["ingredients"]) == 3
    assert any(i["name"] == "Pistachios" for i in updated["ingredients"])


def test_async_recipe_generation_and_crud():
    gen_resp = client.post(
        "/api/recipes/generate",
        json={
            "recipe_name": "Test Punjabi Gajar Halwa",
            "language": "Punjabi",
            "cuisine": "Punjabi",
            "category": "Dessert",
            "description": "Hackathon integration test",
            "use_demo_scenario": True,
        },
    )
    assert gen_resp.status_code == 202
    job = gen_resp.json()
    job_id = job["job_id"]

    final_job = None
    for _ in range(30):
        poll = client.get(f"/api/processing/{job_id}")
        assert poll.status_code == 200
        final_job = poll.json()
        if final_job["status"] in ("completed", "failed"):
            break
        time.sleep(0.1)

    assert final_job is not None
    assert final_job["status"] == "completed"
    recipe_id = final_job["recipe_id"]

    # Retrieve generated recipe
    rec_resp = client.get(f"/api/recipes/{recipe_id}")
    assert rec_resp.status_code == 200
    recipe = rec_resp.json()
    assert recipe["recipe_name"] == "Test Punjabi Gajar Halwa"
    assert len(recipe["traditional_wisdom"]) >= 2
    assert len(recipe["steps"]) == 4
    assert any("thod" in w["original_expression"].lower() for w in recipe["traditional_wisdom"])

    # Update recipe
    upd_resp = client.put(
        f"/api/recipes/{recipe_id}",
        json={"confirmed_by_user": True, "story_note": "Verified with Dadi."},
    )
    assert upd_resp.status_code == 200
    assert upd_resp.json()["confirmed_by_user"] is True

    # Edit transcript segment
    segs = recipe["transcript"]
    segs[0]["original_phrase"] = "Carrots nu dho ke grate kar lo."
    tr_resp = client.put(
        f"/api/transcription/{recipe_id}",
        json={"transcript": segs},
    )
    assert tr_resp.status_code == 200
    assert tr_resp.json()["transcript"][0]["edited"] is True

    # Dashboard includes recipe
    dash = client.get("/api/dashboard")
    assert dash.status_code == 200
    assert dash.json()["total_recipes"] >= 1

    # Delete test recipe
    del_resp = client.delete(f"/api/recipes/{recipe_id}")
    assert del_resp.status_code == 204


def test_validator_never_invents_quantities():
    raw = {
        "recipe_id": "test_val",
        "recipe_name": "Validator Check",
        "language": "Hindi",
        "ingredients": [
            {
                "id": "i1",
                "name": "Milk",
                "confidence": "low",
                "estimated_quantity": None,
                "confirmed": False,
            }
        ],
        "steps": [
            {
                "step_number": 1,
                "instruction": "Add milk gradually.",
                "approximate_duration": "10 minutes",
                "duration_supported_by_recording": False,
            }
        ],
    }
    doc = validate_recipe_json(raw)
    assert doc.ingredients[0].estimated_quantity == "Needs confirmation"
    assert doc.ingredients[0].uncertain_label == "Uncertain — please confirm"
    assert doc.steps[0].approximate_duration is None


def test_dadis_secret_deduplication_semantics_and_certainty():
    from app.agents.recipe_agent import extract_traditional_wisdom
    from app.models.recipe import IngredientItem, TranscriptSegment

    # Confirming Carrots must NOT mark Milk or Ghee as Confirmed!
    ingredients = [
        IngredientItem(
            id="i_carrots",
            name="Carrots",
            regional_name="Gajar",
            confirmed=True,
            estimated_quantity="1 kg",
            unit="kg",
        ),
        IngredientItem(
            id="i_milk",
            name="Milk",
            regional_name="Dudh",
            confirmed=False,
            estimated_quantity="Needs confirmation",
        ),
        IngredientItem(
            id="i_ghee",
            name="Ghee",
            regional_name="Desi Ghee",
            confirmed=False,
            estimated_quantity="Needs confirmation",
        ),
        IngredientItem(
            id="i_sugar",
            name="Sugar",
            regional_name="Cheeni",
            confirmed=True,
            estimated_quantity="150 g",
            unit="g",
        ),
    ]

    transcript = [
        TranscriptSegment(
            id="s1",
            timestamp="00:35",
            seconds=35.0,
            original_phrase="Kadhai vich andaze naal thoda jeha desi ghee garam karo.",
            language="Punjabi",
        ),
        # Near-duplicate ASR overlap for the exact same ghee-heating instruction -> should merge
        TranscriptSegment(
            id="s1_dup",
            timestamp="00:35",
            seconds=35.0,
            original_phrase="Kadai vich andaze se thoda sa desi ghee garam karo.",
            language="Punjabi",
        ),
        # Distinct action/moment using "thoda jeha" -> must remain separate!
        TranscriptSegment(
            id="s2",
            timestamp="01:30",
            seconds=90.0,
            original_phrase="Ab thoda jeha dudh pa deo, zarurat anusaar.",
            language="Punjabi",
        ),
        # Confirmed ingredient reference + handful visual estimate
        TranscriptSegment(
            id="s3",
            timestamp="",  # Empty timestamp must stay None, never invented!
            seconds=0.0,
            original_phrase="Zarurat anusaar cheeni te ik mutthi bhar badam pa deo.",
            language="Punjabi",
        ),
    ]

    wisdom = extract_traditional_wisdom(
        transcript=transcript,
        frames=[],
        ingredients=ingredients,
        language="Punjabi",
        is_demo=False,
        has_real_video=False,
    )

    # s1 and s1_dup merged; s2 and s3 kept separate -> exactly 3 items
    assert len(wisdom) == 3

    ghee_item = wisdom[0]
    assert ghee_item.action_type == "heat"
    assert ghee_item.simple_translation == "Heat a little desi ghee in the kadai, using your judgement."
    assert ghee_item.cooking_action == "Add a small portion of ghee and warm it gently."
    assert "kadai size" in ghee_item.what_cook_means.lower()
    assert ghee_item.simple_translation != ghee_item.cooking_action != ghee_item.what_cook_means
    assert ghee_item.quantity_certainty == "Unknown"
    assert "needs confirmation" in ghee_item.quantity_note.lower()
    assert "no video frame evidence" in ghee_item.visual_cooking_cue.lower()
    assert any("Andaze naal" in e for e in ghee_item.preserved_expressions)
    assert any("Thoda jeha" in e for e in ghee_item.preserved_expressions)
    assert ghee_item.evidence_source == "transcript_only"

    milk_item = wisdom[1]
    assert milk_item.action_type == "add"
    assert milk_item.quantity_certainty == "Unknown"  # Carrots confirmed did NOT leak to Milk
    assert milk_item.timestamp == "01:30"

    sugar_almonds_item = wisdom[2]
    assert sugar_almonds_item.quantity_certainty == "Confirmed"  # Sugar was confirmed at 150 g
    assert sugar_almonds_item.timestamp is None  # No fake timestamp invented


def test_hackathon_gajar_halwa_demo_wisdom():
    resp = client.post("/api/demo/gajar-halwa")
    assert resp.status_code == 200
    demo = resp.json()
    assert demo["is_demo"] is True
    assert demo["recipe_name"] == "Dadi's Traditional Punjabi Gajar Ka Halwa"

    steps = demo["steps"]
    assert len(steps) == 4
    assert [(s["step_number"], s["cooking_stage"], s["instruction"]) for s in steps] == [
        (1, "Prepare the Carrots", "Wash, peel and grate the carrots."),
        (2, "Cook with Milk", "Add grated carrots and milk to a kadai and cook."),
        (3, "Add Sugar", "When the milk has reduced, add a little sugar."),
        (4, "Roast the Halwa", "Add desi ghee and roast thoroughly until the colour changes."),
    ]
    assert steps[0]["ingredients_used"] == ["Carrots"]
    assert steps[1]["ingredients_used"] == ["Carrots", "Milk"]
    assert steps[2]["ingredients_used"] == ["Sugar"]
    assert steps[3]["ingredients_used"] == ["Desi Ghee"]

    for step in steps:
        assert step["cooking_tip"] == ""
        assert "Almonds" not in step["ingredients_used"]
        assert "Cardamom" not in step["ingredients_used"]

    for ing in demo["ingredients"]:
        assert ing["estimated_quantity"] == "Needs confirmation"
        assert ing["needs_confirmation"] is True
        assert ing["confirmed"] is False

    # Re-instantiating RecipeService simulates server restart -> demo remains exact 4 steps
    from app.services.recipe_service import RecipeService

    reloaded = RecipeService().get_recipe("demo_dadi_gajar_ka_halwa")
    assert reloaded is not None
    assert len(reloaded.steps) == 4
    assert [s.cooking_stage for s in reloaded.steps] == [
        "Prepare the Carrots",
        "Cook with Milk",
        "Add Sugar",
        "Roast the Halwa",
    ]

    wisdom = demo["traditional_wisdom"]
    assert len(wisdom) >= 2
    expressions = [w["original_expression"] for w in wisdom]
    assert len(expressions) == len(set(expressions))


def test_ingredient_full_lifecycle_persistence_and_recipe_transfer():
    # 1. Load sample tray and verify no fake confidence scores
    sample_resp = client.post(
        "/api/ingredients/analyze",
        data={"source_type": "sample", "use_sample_image": "true"},
    )
    assert sample_resp.status_code == 200
    sample = sample_resp.json()
    assert sample["is_demo"] is True
    for item in sample["ingredients"]:
        assert item["confidence_score"] is None

    analysis_id = sample["analysis_id"]

    # 2. Edit name, regional name, category, form, quantity, unit; remove items; add manual item; confirm
    kept = sample["ingredients"][:2]  # Carrots and Milk only (4 sample items removed)
    kept[0]["name"] = "Red Winter Carrots"
    kept[0]["regional_name"] = "Laal Gajar"
    kept[0]["category"] = "Fresh Vegetable"
    kept[0]["form"] = "raw"
    kept[0]["estimated_quantity"] = "1"
    kept[0]["unit"] = "kg"
    kept[0]["confirmed"] = True

    kept[1]["estimated_quantity"] = "Needs confirmation"
    kept[1]["confirmed"] = False

    kept.append(
        {
            "id": "ing_khoya_1",
            "name": "Khoya",
            "regional_name": "Mawa",
            "category": "Dairy",
            "confidence": "high",
            "confidence_score": None,
            "estimated_quantity": "200",
            "unit": "g",
            "visual_description": "Manually added by family cook.",
            "form": "cooked",
            "needs_confirmation": False,
            "confirmed": True,
        }
    )

    save_resp = client.put(f"/api/ingredients/{analysis_id}", json={"ingredients": kept})
    assert save_resp.status_code == 200
    saved = save_resp.json()
    assert saved["ingredients"][0]["quantity_source"] == "user_confirmed"
    assert saved["ingredients"][1]["quantity_source"] == "needs_confirmation"

    # 3. Re-fetch simulating navigating away and returning
    refetch = client.get(f"/api/ingredients/{analysis_id}")
    assert refetch.status_code == 200
    persisted = refetch.json()["ingredients"]
    assert len(persisted) == 3
    assert persisted[0]["name"] == "Red Winter Carrots"
    assert persisted[0]["regional_name"] == "Laal Gajar"
    assert persisted[2]["name"] == "Khoya"

    # 4. Transfer confirmed list into recipe generation and verify removed sample items do NOT reappear
    gen_resp = client.post(
        "/api/recipes/generate",
        json={
            "recipe_name": "Transferred Ingredients Halwa",
            "language": "Punjabi",
            "confirmed_ingredients": persisted,
            "confirmed_ingredients_provided": True,
            "use_demo_scenario": True,
        },
    )
    assert gen_resp.status_code == 202
    job_id = gen_resp.json()["job_id"]
    job = client.get(f"/api/processing/{job_id}").json()
    assert job["status"] == "completed"

    recipe = client.get(f"/api/recipes/{job['recipe_id']}").json()
    names = [i["name"] for i in recipe["ingredients"]]
    assert names == ["Red Winter Carrots", "Milk", "Khoya"]
    assert "Green Cardamom (Uncertain — please confirm)" not in names
    assert "Almonds" not in names
    assert recipe["ingredients"][0]["estimated_quantity"] == "1"
    assert recipe["ingredients"][0]["unit"] == "kg"

    # Cleanup test recipe
    assert client.delete(f"/api/recipes/{job['recipe_id']}").status_code == 204


def test_invalid_image_rejected_and_manual_save_persists():
    bad_resp = client.post(
        "/api/ingredients/analyze",
        data={"source_type": "image"},
        files={"file": ("corrupt.jpg", io.BytesIO(b"not-a-real-jpeg"), "image/jpeg")},
    )
    assert bad_resp.status_code == 400

    manual_resp = client.post(
        "/api/ingredients/manual",
        json={
            "ingredients": [
                {
                    "id": "m1",
                    "name": "Desi Ghee",
                    "regional_name": "Ghee",
                    "category": "Cooking fat",
                    "form": "raw",
                    "estimated_quantity": "3",
                    "unit": "tbsp",
                    "confirmed": True,
                }
            ]
        },
    )
    assert manual_resp.status_code == 201
    manual_id = manual_resp.json()["analysis_id"]
    assert client.get(f"/api/ingredients/{manual_id}").status_code == 200


def test_recipe_generation_mapping_preservation_missing_items_and_no_invented_specs():
    # Supplied ingredients include one item (Green Cardamom) not mentioned in spoken steps
    supplied = [
        {
            "id": "g1",
            "name": "Red Winter Carrots",
            "regional_name": "Gajar",
            "category": "Vegetable",
            "form": "raw",
            "estimated_quantity": "1",
            "unit": "kg",
            "confirmed": True,
        },
        {
            "id": "g2",
            "name": "Desi Ghee",
            "regional_name": "Ghee",
            "category": "Cooking fat",
            "form": "raw",
            "estimated_quantity": "Needs confirmation",
            "confirmed": False,
        },
        {
            "id": "g3",
            "name": "Sugar",
            "regional_name": "Cheeni",
            "category": "Sweetener",
            "form": "raw",
            "estimated_quantity": "Needs confirmation",
            "confirmed": False,
        },
        {
            "id": "g4",
            "name": "Almonds",
            "regional_name": "Badam",
            "category": "Dry fruit",
            "form": "raw",
            "estimated_quantity": "Needs confirmation",
            "confirmed": False,
        },
        {
            "id": "g5",
            "name": "Green Cardamom",
            "regional_name": "Elaichi",
            "category": "Spice",
            "form": "raw",
            "estimated_quantity": "Needs confirmation",
            "confirmed": False,
        },
    ]

    spoken_lines = [
        "Kadhai vich andaze naal thoda jeha desi ghee garam karo.",
        "Carrots nu changi tarah bhun lo jadon tak rang badal na jaave.",
        "Swad anusaar cheeni te ik mutthi bhar badam pa deo.",
    ]

    resp = client.post(
        "/api/recipes/from-transcript",
        json={
            "recipe_name": "Gajar Halwa Precision Check",
            "language": "Punjabi",
            "transcript_text": "\n".join(spoken_lines),
            "source_type": "live_dictation",
            "confirmed_ingredients": supplied,
            "confirmed_ingredients_provided": True,
        },
    )
    assert resp.status_code == 201
    recipe = resp.json()

    # 1. Exact phrase preservation without inventing extra cooking steps
    assert len(recipe["steps"]) == 3
    for idx, expected_phrase in enumerate(spoken_lines):
        assert recipe["steps"][idx]["original_phrase"] == expected_phrase

    # 2. Multi-ingredient & edited-name mapping per stage
    assert recipe["steps"][0]["ingredients_used"] == ["Desi Ghee"]
    assert recipe["steps"][1]["ingredients_used"] == ["Red Winter Carrots"]
    assert recipe["steps"][2]["ingredients_used"] == ["Sugar", "Almonds"]

    # 3. Missing/unmentioned supplied ingredient tracked without inventing a fake step
    assert recipe["unassigned_ingredients"] == ["Green Cardamom"]
    assert any("Green Cardamom" in note and "no step was invented" in note for note in recipe["uncertain_details"])

    # 4. No repetitive generic visual observations or claimed visual analysis when no video/image exists
    for step in recipe["steps"]:
        assert step["visual_source"] == "none"
        assert step["visual_cue"] == ""
        assert step["visual_reference_url"] is None
        # 5. No invented durations, temperatures, or stirring intervals
        assert step["approximate_duration"] is None
        assert "20–30 seconds" not in step["cooking_tip"]
        assert "°c" not in step["cooking_tip"].lower()
        assert "minutes" not in step["cooking_tip"].lower()

    # 6. Separation of unverified notes & preservation of traditional expressions
    assert len(recipe["steps"][0]["unverified_notes"]) >= 1
    assert len(recipe["steps"][2]["unverified_notes"]) >= 1
    wisdom_exprs = " ".join(
        expr for w in recipe["traditional_wisdom"] for expr in w["preserved_expressions"]
    ).lower()
    assert "thoda jeha" in wisdom_exprs
    assert "andaze naal" in wisdom_exprs
    assert "changi tarah bhun lo" in wisdom_exprs

    assert client.delete(f"/api/recipes/{recipe['recipe_id']}").status_code == 204



def test_gajar_halwa_four_instruction_transcript_fidelity():
    """
    Regression test verifying that the 4-instruction Punjabi transcript generates
    strictly 4 ordered steps matching original phrasing and ingredient accounting,
    without inventing ghee-heating, garnishing, almomds/cardamom steps, durations,
    or unsupported pouring/separation techniques.
    """
    transcript_lines = [
        "1. Dadi kehndi hai sab ton pehla gajar nu changi tarah kaddukas kar lo.",
        "2. Phir ik kadai vich gajar te doodh pa ke pakao.",
        "3. Jadon doodh ghatt ho jaave, thodi jehi cheeni pao.",
        "4. Phir desi ghee pa ke changi tarah bhun lo, jadon tak rang badal na jaave.",
    ]
    supplied = [
        {"id": "ing_c", "name": "Carrots", "regional_name": "Gajar", "confirmed": False},
        {"id": "ing_m", "name": "Milk", "regional_name": "Dudh", "confirmed": False},
        {"id": "ing_s", "name": "Sugar", "regional_name": "Cheeni", "confirmed": False},
        {"id": "ing_g", "name": "Desi Ghee", "regional_name": "Desi Ghee", "confirmed": False},
        {"id": "ing_a", "name": "Almonds", "regional_name": "Badam", "confirmed": False},
        {"id": "ing_k", "name": "Cardamom", "regional_name": "Elaichi", "confirmed": False},
    ]

    resp = client.post(
        "/api/recipes/from-transcript",
        json={
            "recipe_name": "Dadi's Gajar Ka Halwa",
            "language": "Punjabi",
            "transcript_text": "\n".join(transcript_lines),
            "source_type": "live_dictation",
            "confirmed_ingredients": supplied,
            "confirmed_ingredients_provided": True,
        },
    )
    assert resp.status_code == 201
    recipe = resp.json()

    # Exactly 4 steps in exact chronological order (never 6 steps or invented stages)
    steps = recipe["steps"]
    assert len(steps) == 4
    assert [s["step_number"] for s in steps] == [1, 2, 3, 4]
    assert steps[0]["cooking_stage"] == "Prepare the Carrots"
    assert steps[1]["cooking_stage"] == "Cook with Milk"
    assert steps[2]["cooking_stage"] == "Add Sugar"
    assert steps[3]["cooking_stage"] == "Roast the Halwa"

    assert steps[0]["instruction"] == "Wash, peel and grate the carrots."
    assert steps[1]["instruction"] == "Add grated carrots and milk to a kadai and cook."
    assert steps[2]["instruction"] == "When the milk has reduced, add a little sugar."
    assert steps[3]["instruction"] == "Add desi ghee and roast thoroughly until the colour changes."

    # Exact ingredient mapping per step
    assert steps[0]["ingredients_used"] == ["Carrots"]
    assert steps[1]["ingredients_used"] == ["Carrots", "Milk"]
    assert steps[2]["ingredients_used"] == ["Sugar"]
    assert steps[3]["ingredients_used"] == ["Desi Ghee"]

    # Almonds & Cardamom were not mentioned in speech -> unassigned, never added to steps
    assert recipe["unassigned_ingredients"] == ["Almonds", "Cardamom"]
    for step in steps:
        assert "Almonds" not in step["ingredients_used"]
        assert "Cardamom" not in step["ingredients_used"]
        assert "almond" not in step["instruction"].lower()
        assert "cardamom" not in step["instruction"].lower()
        assert "garam" not in step["cooking_stage"].lower()
        assert "garnish" not in step["cooking_stage"].lower()
        assert "gradually" not in step["cooking_tip"].lower()
        assert "separat" not in step["cooking_tip"].lower()
        assert step["approximate_duration"] is None

    # Original transcript data preserved internally
    assert len(recipe["transcript"]) == 4
    assert "kaddukas kar lo" in recipe["transcript"][0]["original_phrase"]
    assert "bhun lo" in recipe["transcript"][3]["original_phrase"]

    # Unsupported quantities stay unconfirmed
    for ing in recipe["ingredients"]:
        assert ing["estimated_quantity"] == "Needs confirmation"
        assert ing["needs_confirmation"] is True

    assert client.delete(f"/api/recipes/{recipe['recipe_id']}").status_code == 204



def test_video_pipeline_with_dictation_never_falls_back_to_six_demo_steps():
    """
    When dictated instructions are passed alongside video/local processing,
    pipeline must follow those exact 4 spoken instructions without injecting
    sample Almonds or 6 demo frame stages.
    """
    spoken = (
        "Dadi kehndi hai sab ton pehla gajar nu changi tarah kaddukas kar lo.\n"
        "Phir ik kadai vich gajar te doodh pa ke pakao.\n"
        "Jadon doodh ghatt ho jaave, thodi jehi cheeni pao.\n"
        "Phir desi ghee pa ke changi tarah bhun lo, jadon tak rang badal na jaave."
    )
    gen_resp = client.post(
        "/api/recipes/generate",
        json={
            "recipe_name": "Gajar Ka Halwa",
            "language": "Punjabi",
            "dictated_instructions": spoken,
            "use_demo_scenario": False,
        },
    )
    assert gen_resp.status_code == 202
    job_id = gen_resp.json()["job_id"]
    for _ in range(30):
        job = client.get(f"/api/processing/{job_id}").json()
        if job["status"] in ("completed", "failed"):
            break
        time.sleep(0.1)

    assert job["status"] == "completed"
    recipe = client.get(f"/api/recipes/{job['recipe_id']}").json()
    assert len(recipe["steps"]) == 4
    assert recipe["steps"][0]["ingredients_used"] == ["Carrots"]
    assert recipe["steps"][1]["ingredients_used"] == ["Carrots", "Milk"]
    assert recipe["steps"][2]["ingredients_used"] == ["Sugar"]
    assert recipe["steps"][3]["ingredients_used"] == ["Desi Ghee"]
    assert [i["name"] for i in recipe["ingredients"]] == ["Carrots", "Milk", "Desi Ghee", "Sugar"]

    assert client.delete(f"/api/recipes/{recipe['recipe_id']}").status_code == 204



def test_pasted_besan_cheela_instructions_preserve_steps_and_ingredients():
    """
    Submitting pasted English cooking instructions must preserve every specific instruction,
    map extracted ingredients to relevant steps, and never output generic placeholder text.
    """
    pasted_text = (
        "Take besan in a bowl.\n"
        "Add chopped onion, green chilli, coriander leaves, salt and red chilli powder.\n"
        "Add water slowly and mix everything to make a smooth batter. Make sure there are no lumps.\n"
        "Heat a tawa.\n"
        "Spread a little oil on the hot tawa.\n"
        "Pour batter and spread into a round cheela.\n"
        "Cook until the bottom turns golden brown, then flip it. Apply a little oil around the edges and cook the other side until golden brown.\n"
        "Serve hot with green chutney."
    )

    resp = client.post(
        "/api/recipes/from-transcript",
        json={
            "recipe_name": "Besan Cheela",
            "language": "English",
            "cuisine": "North Indian",
            "category": "Breakfast",
            "transcript_text": pasted_text,
            "source_type": "live_dictation",
        },
    )
    assert resp.status_code == 201
    recipe = resp.json()

    # Supporting lump-free instruction merges into Step 3, and both sides merge into ONE Flip & Cook step -> 8 steps
    steps = recipe["steps"]
    assert len(steps) == 8
    assert [s["step_number"] for s in steps] == list(range(1, 9))
    assert steps[2]["cooking_stage"] == "Mix Smooth Batter"
    assert "lump-free" in steps[2]["instruction"].lower()
    assert steps[6]["cooking_stage"] == "Flip & Cook Other Side"
    assert "other side until golden brown" in steps[6]["instruction"].lower()

    banned_placeholders = (
        "cook attentively as instructed",
        "add the ingredient to the pan as instructed",
        "warm the base ingredient gently without scorching",
        "clarification needed",
    )
    for step in steps:
        low_inst = step["instruction"].lower()
        assert all(b not in low_inst for b in banned_placeholders)
        assert step["cooking_stage"] != "Clarification Needed"
        assert "ghee" not in step["cooking_tip"].lower()
        assert step["approximate_duration"] is None

    # Extracted ingredients & accurate per-step mapping (individual array items, no concatenation)
    ing_names = [i["name"] for i in recipe["ingredients"]]
    for expected in (
        "Besan",
        "Onion",
        "Green Chilli",
        "Coriander Leaves",
        "Red Chilli Powder",
        "Salt",
        "Water",
        "Oil",
        "Green Chutney",
    ):
        assert expected in ing_names
    assert recipe["unassigned_ingredients"] == []

    assert steps[0]["ingredients_used"] == ["Besan"]
    assert set(steps[1]["ingredients_used"]) == {
        "Onion",
        "Green Chilli",
        "Coriander Leaves",
        "Red Chilli Powder",
        "Salt",
    }
    assert steps[2]["ingredients_used"] == ["Water"]
    assert steps[4]["ingredients_used"] == ["Oil"]
    assert steps[6]["ingredients_used"] == ["Oil"]
    assert steps[7]["ingredients_used"] == ["Green Chutney"]

    for ing in recipe["ingredients"]:
        assert ing["estimated_quantity"] == "Needs confirmation"
        assert ing["needs_confirmation"] is True

    assert client.delete(f"/api/recipes/{recipe['recipe_id']}").status_code == 204



def test_punjabi_hindi_and_unclear_instructions_handled_without_placeholders():
    """
    Verify Punjabi/Hindi dish steps preserve original instructions and ingredient links
    without generic fallback strings, and unclear input flags for clarification.
    """
    text = (
        "Kadhai vich tel garam karo te pyaaz bhun lo.\n"
        "प्याज भुन जाने पर टमाटर, हल्दी और नमक डालें।\n"
        "asdf qwer ???"
    )
    resp = client.post(
        "/api/recipes/from-transcript",
        json={
            "recipe_name": "Quick Tadka Check",
            "language": "Punjabi",
            "transcript_text": text,
            "source_type": "live_dictation",
        },
    )
    assert resp.status_code == 201
    recipe = resp.json()
    steps = recipe["steps"]
    assert len(steps) == 3

    # Step 1 & 2 preserve ingredients & never emit generic fallback text
    assert "Onion" in steps[0]["ingredients_used"]
    assert "Oil" in steps[0]["ingredients_used"]
    assert {"Onion", "Tomato", "Turmeric", "Salt"}.issubset(set(steps[1]["ingredients_used"]))
    for s in steps[:2]:
        low = s["instruction"].lower()
        assert "cook attentively as instructed" not in low
        assert "add the ingredient to the pan as instructed" not in low

    # Step 3 unclear fragment flagged honestly instead of fabricating cooking advice
    assert steps[2]["cooking_stage"] == "Clarification Needed"
    assert "clarification needed" in steps[2]["instruction"].lower()
    assert steps[2]["needs_confirmation"] is True
    assert any("Clarification" in u or "unclear" in u.lower() for u in recipe["uncertain_details"])

    assert client.delete(f"/api/recipes/{recipe['recipe_id']}").status_code == 204



def test_aloo_paratha_logical_stage_grouping_divide_balls_and_serving_options():
    """
    Verify multi-component fragmented instructions (potato stuffing, dough kneading, resting,
    dividing/filling, rolling, tawa cooking, and serving) consolidate cleanly without marking
    'Divide the dough into small balls' as Clarification Needed, and map Curd/Butter/Pickle.
    """
    aloo_lines = [
        "Boil the potatoes.",
        "Peel and mash the boiled potatoes smoothly.",
        "Add chopped onion, green chilli, coriander leaves, salt, red chilli powder, garam masala and amchur.",
        "Mix everything well to prepare the stuffing.",
        "Take whole wheat flour in a bowl.",
        "Add salt and a little oil.",
        "Add water gradually and knead into a soft dough.",
        "Cover with a damp cloth and let the dough rest.",
        "Divide the dough into small balls.",
        "Flatten a dough ball slightly and dust with dry flour.",
        "Place a portion of potato stuffing in the centre.",
        "Bring the edges together and seal well.",
        "Roll gently into a round paratha.",
        "Heat a tawa.",
        "Place the paratha on the hot tawa and cook until light spots appear.",
        "Flip, apply ghee or oil on both sides and cook until golden brown and crisp.",
        "Serve hot with curd, butter and pickle.",
    ]

    resp = client.post(
        "/api/recipes/from-transcript",
        json={
            "recipe_name": "Aloo Paratha",
            "language": "English",
            "cuisine": "Punjabi",
            "category": "Breakfast",
            "transcript_text": "\n".join(aloo_lines),
            "source_type": "live_dictation",
        },
    )
    assert resp.status_code == 201
    recipe = resp.json()

    steps = recipe["steps"]
    # Consolidated from 17 fragmented lines into logical cooking stages (<= 10)
    assert 7 <= len(steps) <= 10
    assert [s["step_number"] for s in steps] == list(range(1, len(steps) + 1))

    # No step flagged as Clarification Needed (especially "Divide the dough into small balls")
    for step in steps:
        assert step["cooking_stage"] != "Clarification Needed"
        assert "clarification needed" not in step["instruction"].lower()
        assert step["approximate_duration"] is None

    stages = [s["cooking_stage"] for s in steps]
    assert "Boil & Mash Potatoes" in stages
    assert any("Stuffing" in st for st in stages)
    assert "Prepare & Knead Dough" in stages
    assert "Rest the Dough" in stages
    assert "Divide & Fill Dough" in stages
    assert "Roll the Paratha" in stages
    assert any("Cook" in st and "Tawa" in st for st in stages)
    assert "Serve with Curd, Butter & Pickle" in stages

    divide_step = next(s for s in steps if "divide" in s["instruction"].lower())
    assert "divide the dough into small balls" in divide_step["instruction"].lower()

    # Serving accompaniments represented discretely in ingredients & serve step
    ing_names = [i["name"] for i in recipe["ingredients"]]
    for item in ("Wheat Flour", "Potato", "Curd", "Butter", "Pickle"):
        assert item in ing_names
    assert recipe["unassigned_ingredients"] == []

    serve_step = steps[-1]
    assert set(serve_step["ingredients_used"]) == {"Butter", "Curd", "Pickle"}
    assert "curd" in serve_step["instruction"].lower()
    assert "butter" in serve_step["instruction"].lower()
    assert "pickle" in serve_step["instruction"].lower()

    for ing in recipe["ingredients"]:
        assert ing["estimated_quantity"] == "Needs confirmation"
        assert ing["needs_confirmation"] is True

    assert client.delete(f"/api/recipes/{recipe['recipe_id']}").status_code == 204



def test_punjabi_dal_tadka_stage_grouping_tadka_heading_and_coriander_mapping():
    """
    Verify a 22-sentence Punjabi Dal Tadka script consolidates cleanly into 10-13 meaningful steps,
    never labels 'a pinch of asafoetida' tadka as 'Divide Dough into Balls', keeps Coriander Powder
    out of vegetable prep and serving steps, and flags no clear steps as Clarification Needed.
    """
    dal_lines = [
        "Take toor dal in a bowl.",
        "Wash the dal thoroughly with water.",
        "Soak it briefly and drain the water.",
        "Transfer the washed dal to a pressure cooker.",
        "Add water, turmeric powder and salt.",
        "Close the lid and pressure cook until the dal is soft.",
        "Finely chop onion, tomato, ginger, garlic and green chillies.",
        "Chop fresh coriander leaves and keep them aside.",
        "Heat oil or ghee in a kadai.",
        "Add cumin seeds and let them crackle.",
        "Add chopped ginger, garlic and green chillies and saute briefly.",
        "Add chopped onions and saute until golden brown.",
        "Add chopped tomatoes and cook until they turn soft.",
        "Add salt, red chilli powder, turmeric and coriander powder.",
        "Cook the masala until oil separates from the sides.",
        "Add the cooked dal to the masala and mix well.",
        "Add a little warm water if needed to adjust consistency.",
        "Simmer the dal gently so the flavours blend.",
        "Heat desi ghee in a small pan for tadka.",
        "Add cumin seeds, dried red chilli and a pinch of asafoetida to the hot ghee.",
        "Pour the hot tadka over the dal.",
        "Garnish with fresh coriander leaves and serve hot with steamed rice.",
    ]

    resp = client.post(
        "/api/recipes/from-transcript",
        json={
            "recipe_name": "Punjabi Dal Tadka",
            "language": "English",
            "cuisine": "Punjabi",
            "category": "Main Course",
            "transcript_text": "\n".join(dal_lines),
            "source_type": "live_dictation",
        },
    )
    assert resp.status_code == 201
    recipe = resp.json()

    steps = recipe["steps"]
    assert 9 <= len(steps) <= 13
    assert [s["step_number"] for s in steps] == list(range(1, len(steps) + 1))

    for step in steps:
        assert step["cooking_stage"] != "Clarification Needed"
        assert "divide dough" not in step["cooking_stage"].lower()
        assert "clarification needed" not in step["instruction"].lower()
        assert step["approximate_duration"] is None

    stages = [s["cooking_stage"] for s in steps]
    assert "Wash & Prep the Dal" in stages
    assert "Pressure Cook the Dal" in stages
    assert "Chop Vegetables" in stages
    assert "Saute Cumin & Aromatics" in stages
    assert "Cook Tomato Masala" in stages
    assert "Simmer Dal with Masala" in stages
    assert "Prepare Final Tadka" in stages
    assert "Pour Tadka over Dal" in stages
    assert "Garnish & Serve" in stages

    # Ingredient mapping isolation: Coriander Powder ONLY in Masala step, never in Chop Vegetables or Serve
    chop_step = next(s for s in steps if s["cooking_stage"] == "Chop Vegetables")
    assert "Coriander Leaves" in chop_step["ingredients_used"]
    assert "Coriander Powder" not in chop_step["ingredients_used"]
    assert "keep them aside" in chop_step["instruction"].lower()

    masala_step = next(s for s in steps if s["cooking_stage"] == "Cook Tomato Masala")
    assert "Coriander Powder" in masala_step["ingredients_used"]
    assert "Red Chilli Powder" in masala_step["ingredients_used"]

    tadka_step = next(s for s in steps if s["cooking_stage"] == "Prepare Final Tadka")
    assert {"Desi Ghee", "Dried Red Chilli", "Cumin", "Asafoetida"}.issubset(set(tadka_step["ingredients_used"]))

    serve_step = steps[-1]
    assert "Coriander Leaves" in serve_step["ingredients_used"]
    assert "Coriander Powder" not in serve_step["ingredients_used"]
    assert "Rice" in serve_step["ingredients_used"]

    assert recipe["unassigned_ingredients"] == []
    for ing in recipe["ingredients"]:
        assert ing["estimated_quantity"] == "Needs confirmation"
        assert ing["needs_confirmation"] is True

    assert client.delete(f"/api/recipes/{recipe['recipe_id']}").status_code == 204



def test_unseen_palak_paneer_generalization_and_stage_consolidation():
    """
    Verify an unseen recipe ('Palak Paneer') generalizes cleanly without hardcoded dish logic:
    related stages consolidate in chronological order, dynamic headings reflect actual actions,
    ingredients map accurately, and no quantities or durations are fabricated.
    """
    palak_lines = [
        "Wash spinach leaves thoroughly with water.",
        "Blanch the spinach briefly and blend into a smooth puree.",
        "Chop onion, tomato, ginger and garlic.",
        "Heat ghee in a kadai.",
        "Add cumin seeds and let them crackle.",
        "Add chopped ginger, garlic and onion and saute until translucent.",
        "Add chopped tomatoes, turmeric, coriander powder and salt and cook until soft.",
        "Add the spinach puree and paneer cubes to the masala.",
        "Simmer gently so the flavours blend.",
        "Garnish with fresh cream and serve hot.",
    ]

    resp = client.post(
        "/api/recipes/from-transcript",
        json={
            "recipe_name": "Homestyle Palak Paneer",
            "language": "English",
            "cuisine": "North Indian",
            "category": "Main Course",
            "transcript_text": "\n".join(palak_lines),
            "source_type": "live_dictation",
        },
    )
    assert resp.status_code == 201
    recipe = resp.json()

    steps = recipe["steps"]
    assert 6 <= len(steps) <= 9
    assert [s["step_number"] for s in steps] == list(range(1, len(steps) + 1))

    for step in steps:
        assert step["cooking_stage"] != "Clarification Needed"
        assert "divide dough" not in step["cooking_stage"].lower()
        assert step["approximate_duration"] is None

    stages = [s["cooking_stage"] for s in steps]
    assert any("Spinach" in st for st in stages)
    assert any("Saute" in st for st in stages)
    assert "Cook Tomato Masala" in stages
    assert any("Simmer" in st for st in stages)
    assert "Garnish & Serve" in stages

    ing_names = [i["name"] for i in recipe["ingredients"]]
    for expected in ("Spinach", "Paneer", "Cream", "Coriander Powder"):
        assert expected in ing_names
    assert recipe["unassigned_ingredients"] == []

    serve_step = steps[-1]
    assert "Cream" in serve_step["ingredients_used"]

    assert client.delete(f"/api/recipes/{recipe['recipe_id']}").status_code == 204



def test_unseen_tempering_compound_ingredients_and_bilingual_semantics():
    """
    Verify unseen Punjabi/Hindi semantics and compound-vs-base ingredient isolation:
    - Washing/soaking rice never invents 'peel and grate'
    - Heating oil + roasting onion preserves both actions without generic 'Warm the base ingredient'
    - Tempering with a pinch of hing in hot mustard oil never gets labelled 'Divide Dough into Balls'
    - Compound ingredients ('Coconut Milk', 'Mustard Oil', 'Mustard Seeds') never cross-match 'Milk' or 'Oil'.
    """
    lines = [
        "Chawal nu changi tarah dho ke bhigo deo.",
        "Kadhai vich tel garam karo te pyaaz bhun lo.",
        "Add coconut milk and simmer gently.",
        "Heat mustard oil in a small pan for tempering and add mustard seeds, curry leaves and a pinch of asafoetida.",
        "Pour the hot tempering over the curry.",
    ]
    supplied = [
        {"id": "c1", "name": "Rice", "regional_name": "Chawal", "confirmed": False},
        {"id": "c2", "name": "Oil", "regional_name": "Tel", "confirmed": False},
        {"id": "c3", "name": "Onion", "regional_name": "Pyaaz", "confirmed": False},
        {"id": "c4", "name": "Coconut Milk", "regional_name": "Nariyal Ka Dudh", "confirmed": False},
        {"id": "c5", "name": "Milk", "regional_name": "Dudh", "confirmed": False},
        {"id": "c6", "name": "Mustard Oil", "regional_name": "Sarson Ka Tel", "confirmed": False},
        {"id": "c7", "name": "Mustard Seeds", "regional_name": "Rai", "confirmed": False},
        {"id": "c8", "name": "Curry Leaves", "regional_name": "Kadi Patta", "confirmed": False},
        {"id": "c9", "name": "Asafoetida", "regional_name": "Hing", "confirmed": False},
    ]

    resp = client.post(
        "/api/recipes/from-transcript",
        json={
            "recipe_name": "Spiced Coconut Tempering Curry",
            "language": "Punjabi",
            "cuisine": "Indian",
            "category": "Main Course",
            "transcript_text": "\n".join(lines),
            "source_type": "live_dictation",
            "confirmed_ingredients": supplied,
            "confirmed_ingredients_provided": True,
        },
    )
    assert resp.status_code == 201
    recipe = resp.json()
    steps = recipe["steps"]
    assert len(steps) == 5

    # Step 1: Wash & soak rice without invented peel/grate
    s1_low = steps[0]["instruction"].lower()
    assert "wash" in s1_low and "soak" in s1_low and "rice" in s1_low
    assert "peel" not in s1_low and "grate" not in s1_low

    # Step 2: Heat oil in kadai & roast onion without generic placeholder
    s2_low = steps[1]["instruction"].lower()
    assert "warm the base ingredient" not in s2_low
    assert "oil" in s2_low and "onion" in s2_low

    # Step 3: Coconut Milk matched WITHOUT falsely mapping plain 'Milk'
    assert "Coconut Milk" in steps[2]["ingredients_used"]
    assert "Milk" not in steps[2]["ingredients_used"]

    # Step 4: Tempering label & Mustard Oil / Seeds isolation without 'Divide Dough into Balls'
    assert "divide dough" not in steps[3]["cooking_stage"].lower()
    assert "Tempering" in steps[3]["cooking_stage"] or "Tadka" in steps[3]["cooking_stage"]
    assert {"Mustard Oil", "Mustard Seeds", "Curry Leaves", "Asafoetida"}.issubset(
        set(steps[3]["ingredients_used"])
    )
    assert "Oil" not in steps[3]["ingredients_used"]

    assert client.delete(f"/api/recipes/{recipe['recipe_id']}").status_code == 204


def test_real_video_upload_never_falls_back_to_gajar_halwa_when_bedrock_unavailable(monkeypatch, tmp_path):
    """
    Uploading a real video without dictated instructions when Amazon Bedrock is unavailable
    must fail honestly and request user instructions instead of substituting demo Gajar Ka Halwa.
    """
    from PIL import Image
    from app.config import get_settings
    from app.services.bedrock_service import BedrockService
    from app.services.video_service import VideoService

    settings = get_settings()
    video_name = "test_salad_clip.mp4"
    video_path = settings.storage_path / "videos" / video_name
    video_path.write_bytes(b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom")

    frame_file = tmp_path / "frame_01.jpg"
    Image.new("RGB", (64, 64), color=(120, 180, 90)).save(frame_file, format="JPEG")

    monkeypatch.setattr(BedrockService, "_use_aws", lambda self: False)
    monkeypatch.setattr(
        VideoService,
        "extract_audio",
        lambda self, vp, jid: {"extracted": False, "reason": "Silent video", "local_path": None, "s3_key": None},
    )
    monkeypatch.setattr(
        VideoService,
        "extract_frames",
        lambda self, vp, jid, num_frames=6: [
            {
                "frame_index": 0,
                "seconds": 2.0,
                "timestamp": "00:02",
                "filename": f"{jid}_frame_01.jpg",
                "local_path": str(frame_file),
                "s3_key": None,
                "image_url": f"/api/media/frames/{jid}_frame_01.jpg",
            }
        ],
    )

    try:
        gen_resp = client.post(
            "/api/recipes/generate",
            json={
                "recipe_name": "Fresh Vegetable Salad",
                "language": "English",
                "video_id": "vid_salad_test",
                "video_filename": video_name,
                "video_url": f"/api/media/videos/{video_name}",
                "use_demo_scenario": False,
            },
        )
        assert gen_resp.status_code == 202
        job_id = gen_resp.json()["job_id"]
        assert gen_resp.json()["is_demo"] is False

        for _ in range(30):
            job = client.get(f"/api/processing/{job_id}").json()
            if job["status"] in ("completed", "failed"):
                break
            time.sleep(0.05)

        assert job["status"] == "failed"
        assert job["is_demo"] is False
        assert "cooking instructions" in (job["error"] or "").lower()
        assert client.get(f"/api/recipes/{job['recipe_id']}").status_code == 404
    finally:
        if video_path.exists():
            video_path.unlink()


def test_video_with_instructions_extracts_frames_for_manual_linking_and_crud_without_bedrock(
    monkeypatch, tmp_path
):
    """
    Verify Bedrock-free video recipe workflow:
    - /api/health reports bedrock disabled
    - Uploading a cooking video with Wispr/typed instructions generates accurate steps & ingredients
    - Extracted FFmpeg frames appear honestly in cooking_timeline without fake visual descriptions
      or blind auto-attachment to steps (visual_source='none' initially)
    - User can manually link an extracted frame to a step, edit metadata/ingredients, search/filter
      saved recipes, and delete cleanly without ever pulling in demo Gajar Halwa data.
    """
    from PIL import Image
    from app.config import get_settings
    from app.services.video_service import VideoService

    health = client.get("/api/health").json()
    assert health["services"]["bedrock"]["status"] == "disabled"
    assert health["services"]["bedrock"]["configured"] is False

    settings = get_settings()
    video_name = "test_salad_no_bedrock.mp4"
    video_path = settings.storage_path / "videos" / video_name
    video_path.write_bytes(b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom")

    frame_files = []
    for idx in range(3):
        fp = tmp_path / f"salad_clip_{idx}.jpg"
        Image.new("RGB", (64, 64), color=(80 + idx * 30, 170, 90)).save(fp, format="JPEG")
        frame_files.append(fp)

    def fake_extract_frames(self, vp, jid, num_frames=6):
        return [
            {
                "frame_index": idx,
                "seconds": float(idx * 2 + 1),
                "timestamp": f"00:0{idx * 2 + 1}",
                "filename": f"{jid}_frame_0{idx + 1}.jpg",
                "local_path": str(frame_files[idx]),
                "s3_key": None,
                "image_url": f"/api/media/frames/{jid}_frame_0{idx + 1}.jpg",
            }
            for idx in range(3)
        ]

    monkeypatch.setattr(
        VideoService,
        "extract_audio",
        lambda self, vp, jid: {"extracted": False, "reason": "No audio", "local_path": None, "s3_key": None},
    )
    monkeypatch.setattr(VideoService, "extract_frames", fake_extract_frames)

    try:
        gen_resp = client.post(
            "/api/recipes/generate",
            json={
                "recipe_name": "Fresh Mint Onion Salad",
                "language": "English",
                "cuisine": "Indian",
                "category": "Salad",
                "video_id": "vid_salad_nobedrock",
                "video_filename": video_name,
                "video_url": f"/api/media/videos/{video_name}",
                "dictated_instructions": (
                    "Slice the white onions thinly.\n"
                    "Chop fresh mint leaves and add lemon juice and salt.\n"
                    "Toss everything together in a bowl and serve fresh."
                ),
                "use_demo_scenario": False,
            },
        )
        assert gen_resp.status_code == 202
        job_id = gen_resp.json()["job_id"]

        for _ in range(30):
            job = client.get(f"/api/processing/{job_id}").json()
            if job["status"] in ("completed", "failed"):
                break
            time.sleep(0.05)

        assert job["status"] == "completed"
        assert job["is_demo"] is False
        recipe = client.get(f"/api/recipes/{job['recipe_id']}").json()
        recipe_id = recipe["recipe_id"]

        assert recipe["recipe_name"] == "Fresh Mint Onion Salad"
        assert recipe["is_demo"] is False
        ing_names = {i["name"] for i in recipe["ingredients"]}
        assert {"Onion", "Mint Leaves", "Lemon Juice", "Salt"}.issubset(ing_names)
        assert "Carrots" not in ing_names and "Milk" not in ing_names

        # Extracted frames saved in timeline honestly, never auto-attached without verification
        timeline = recipe["cooking_timeline"]
        assert len(timeline) == 3
        assert all(obs["cooking_stage"] == "Unassigned video frame" for obs in timeline)
        assert all(s["visual_source"] == "none" and s["visual_reference_url"] is None for s in recipe["steps"])

        # Manually associate frame 0 with Step 1 and save via PUT /api/recipes/{recipe_id}
        edited_steps = recipe["steps"]
        edited_steps[0]["visual_source"] = "video_frame"
        edited_steps[0]["visual_reference_url"] = timeline[0]["image_url"]
        edited_steps[0]["visual_cue"] = "User-linked video frame (00:01)"

        upd = client.put(
            f"/api/recipes/{recipe_id}",
            json={
                "recipe_name": "Auntie's Crisp Onion Mint Salad",
                "steps": edited_steps,
            },
        )
        assert upd.status_code == 200
        saved_edit = upd.json()
        assert saved_edit["recipe_name"] == "Auntie's Crisp Onion Mint Salad"
        assert saved_edit["steps"][0]["visual_source"] == "video_frame"
        assert f"{job_id}_frame_01.jpg" in saved_edit["steps"][0]["visual_reference_url"]

        # Verify search and category filtering
        found = client.get("/api/recipes", params={"search": "Mint", "category": "Salad"}).json()
        assert any(r["recipe_id"] == recipe_id for r in found)

        assert client.delete(f"/api/recipes/{recipe_id}").status_code == 204
    finally:
        if video_path.exists():
            video_path.unlink()


def test_real_image_upload_without_bedrock_fails_gracefully_never_returns_sample_halwa():
    """Uploading a real ingredient photo when Bedrock is disabled returns 503, not sample Halwa."""
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (48, 48), color=(90, 160, 80)).save(buf, format="JPEG")
    buf.seek(0)

    resp = client.post(
        "/api/ingredients/analyze",
        data={"source_type": "image", "use_sample_image": "false"},
        files={"file": ("salad_bowl.jpg", buf, "image/jpeg")},
    )
    assert resp.status_code == 503
    assert "disabled" in resp.json()["detail"].lower() or "bedrock" in resp.json()["detail"].lower()


def test_recipe_management_audit_search_edit_restart_delete():
    """Verify regional/category search, full editing, local restart persistence, and deletion."""
    from app.services.recipe_service import RecipeService

    gen = client.post(
        "/api/recipes/from-transcript",
        json={
            "recipe_name": "Nani's Jeera Aloo",
            "language": "Hindi",
            "cuisine": "North Indian",
            "category": "Main Course",
            "description": "Quick homestyle cumin potatoes.",
            "transcript_text": (
                "1. Peel and cube boiled potatoes. "
                "2. Heat mustard oil in a kadai, add cumin seeds, potatoes, turmeric, and salt. "
                "3. Mix gently and garnish with fresh coriander."
            ),
            "confirmed_ingredients": [
                {"id": "ing_aloo", "name": "Potatoes", "regional_name": "Aloo", "category": "Vegetable"},
                {"id": "ing_dhaniya", "name": "Coriander leaves", "regional_name": "Dhaniya", "category": "Herb"},
            ],
            "confirmed_ingredients_provided": True,
        },
    )
    assert gen.status_code == 201, gen.text
    recipe_id = gen.json()["recipe_id"]

    try:
        # Search by regional ingredient name and category
        by_regional = client.get("/api/recipes", params={"search": "Dhaniya"}).json()
        assert any(r["recipe_id"] == recipe_id for r in by_regional)

        by_category = client.get("/api/recipes", params={"search": "Main Course"}).json()
        assert any(r["recipe_id"] == recipe_id for r in by_category)

        # Edit fields (title, category, description, story_note, ingredients, steps)
        recipe = client.get(f"/api/recipes/{recipe_id}").json()
        recipe["story_note"] = "Nani's weekday tiffin staple."
        recipe["category"] = "Everyday Side"
        recipe["ingredients"].append(
            {
                "id": "ing_haldi",
                "name": "Turmeric",
                "regional_name": "Haldi",
                "category": "Spice",
                "estimated_quantity": None,
                "unit": None,
            }
        )
        recipe["steps"][0]["instruction"] = "Cut boiled potatoes into bite-sized cubes."

        upd = client.put(f"/api/recipes/{recipe_id}", json=recipe)
        assert upd.status_code == 200, upd.text
        assert upd.json()["story_note"] == "Nani's weekday tiffin staple."
        assert upd.json()["category"] == "Everyday Side"
        assert any(i["name"] == "Turmeric" for i in upd.json()["ingredients"])

        # Restart persistence: fresh RecipeService instance loads edited data from disk
        fresh_service = RecipeService()
        persisted = fresh_service.get_recipe(recipe_id)
        assert persisted is not None
        assert persisted.story_note == "Nani's weekday tiffin staple."
        assert persisted.category == "Everyday Side"
    finally:
        assert client.delete(f"/api/recipes/{recipe_id}").status_code == 204
        assert client.get(f"/api/recipes/{recipe_id}").status_code == 404







