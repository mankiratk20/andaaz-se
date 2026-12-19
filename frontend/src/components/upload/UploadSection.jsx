import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { api } from '../../api/client';
import { UploadIcon } from '../ui/Icons';
import Reveal from '../ui/Reveal';
import Arrow from '../ui/Arrow';
import './upload.css';

const AUDIO_EXTS = ['.mp3', '.wav', '.m4a', '.aac', '.ogg', '.flac'];
const VIDEO_EXTS = ['.mp4', '.mov', '.webm', '.avi', '.mkv'];
const ACCEPT = [...AUDIO_EXTS, ...VIDEO_EXTS, 'audio/*', 'video/*'].join(',');

function formatSize(bytes = 0) {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function Uploader({ onRecipeTransfer }) {
  const navigate = useNavigate();
  const inputRef = useRef(null);
  const depth = useRef(0);

  const [dragging, setDragging] = useState(false);
  const [file, setFile] = useState(null);
  const [previewUrl, setPreviewUrl] = useState('');
  const [mediaKind, setMediaKind] = useState('video');
  const [language, setLanguage] = useState('Punjabi');
  const [status, setStatus] = useState('idle');
  const [uploadedAsset, setUploadedAsset] = useState(null);
  const [transcriptResult, setTranscriptResult] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    const prevent = (event) => event.preventDefault();
    window.addEventListener('dragover', prevent);
    window.addEventListener('drop', prevent);
    return () => {
      window.removeEventListener('dragover', prevent);
      window.removeEventListener('drop', prevent);
    };
  }, []);

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  const selectFile = (candidate) => {
    if (!candidate) return;
    const lower = candidate.name.toLowerCase();
    const isAudio = candidate.type.startsWith('audio/') || AUDIO_EXTS.some((ext) => lower.endsWith(ext));
    const isVideo = candidate.type.startsWith('video/') || VIDEO_EXTS.some((ext) => lower.endsWith(ext));

    if (!isAudio && !isVideo) {
      setError('Please choose a cooking video (.mp4, .mov, .webm) or voice recording (.m4a, .mp3, .wav).');
      return;
    }

    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setFile(candidate);
    setPreviewUrl(URL.createObjectURL(candidate));
    setMediaKind(isAudio && !lower.endsWith('.webm') ? 'audio' : isVideo ? 'video' : 'audio');
    setUploadedAsset(null);
    setTranscriptResult(null);
    setError('');
    setStatus('selected');
  };

  const reset = () => {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setFile(null);
    setPreviewUrl('');
    setUploadedAsset(null);
    setTranscriptResult(null);
    setError('');
    setStatus('idle');
    if (inputRef.current) inputRef.current.value = '';
  };

  const handleUpload = async () => {
    if (!file) return;
    setError('');
    setStatus('uploading');
    try {
      if (mediaKind === 'audio') {
        const asset = await api.uploadRecipeAudio(file, null, `Uploaded voice recording (${language})`);
        setUploadedAsset(asset);
        setStatus('uploaded');
      } else {
        const asset = await api.uploadMedia(file, 'video');
        setUploadedAsset(asset);
        setStatus('uploaded');
      }
    } catch (err) {
      setError(err.message || 'Upload could not be completed. Please try again.');
      setStatus('failed');
    }
  };

  const handleTranscribeAudio = async (assetId) => {
    const id = assetId || uploadedAsset?.asset_id;
    if (!id) return;
    setError('');
    setStatus('transcribing');
    try {
      const result = await api.transcribeAudioAsset(id, language);
      setTranscriptResult(result);
      if (result.status === 'failed') {
        setError(
          result.error_message ||
            'Audio transcription is unavailable right now. Your recording remains saved for retry.'
        );
        setStatus('failed');
      } else {
        setStatus('completed');
      }
    } catch (err) {
      setError(
        err.message ||
          'Audio transcription could not run. Your uploaded recording is retained so you can retry.'
      );
      setStatus('failed');
    }
  };

  const handleContinueToCreate = () => {
    const payload = {
      uploadedAsset,
      mediaKind,
      language,
      transcriptText: transcriptResult?.transcript_text || '',
      originalName: file?.name || uploadedAsset?.original_filename || uploadedAsset?.filename || '',
    };
    if (onRecipeTransfer) {
      onRecipeTransfer(payload);
      return;
    }
    navigate('/create', { state: { uploadedRecording: payload } });
  };

  const statusLabel = {
    idle: 'Ready for a recording',
    selected: 'Ready to save',
    uploading: 'Uploading securely…',
    uploaded: 'Saved in family storage',
    transcribing: 'Transcribing voice note…',
    completed: 'Transcript ready',
    failed: 'Needs attention',
  }[status];

  const assetRef = uploadedAsset?.asset_id || uploadedAsset?.media_id;
  const isS3 =
    uploadedAsset?.storage_mode === 'aws_s3' || uploadedAsset?.storage_mode === 's3';

  return (
    <div className="uploader">
      <div className="uploader__head">
        <span className={`status status--${status}`}>
          <span className="status__dot" aria-hidden="true" />
          {statusLabel}
        </span>
        <span className="uploader__hint">Video (MP4, MOV, WebM) or Audio (M4A, MP3, WAV)</span>
      </div>

      <div className="ed-field" style={{ maxWidth: '14rem' }}>
        <label htmlFor="upload-lang">Spoken Language</label>
        <select
          id="upload-lang"
          className="ed-select"
          value={language}
          onChange={(e) => setLanguage(e.target.value)}
        >
          <option value="Punjabi">Punjabi</option>
          <option value="Hindi">Hindi</option>
          <option value="English">English</option>
        </select>
      </div>

      {!file ? (
        <div
          className={`dropzone${dragging ? ' is-dragging' : ''}`}
          role="button"
          tabIndex={0}
          aria-label="Choose a cooking video or audio recording to upload"
          onClick={() => inputRef.current?.click()}
          onKeyDown={(e) => {
            if (e.key === 'Enter' || e.key === ' ') {
              e.preventDefault();
              inputRef.current?.click();
            }
          }}
          onDragEnter={(e) => {
            e.preventDefault();
            depth.current += 1;
            setDragging(true);
          }}
          onDragOver={(e) => e.preventDefault()}
          onDragLeave={() => {
            depth.current -= 1;
            if (depth.current <= 0) setDragging(false);
          }}
          onDrop={(e) => {
            e.preventDefault();
            depth.current = 0;
            setDragging(false);
            const dropped = e.dataTransfer.files;
            if (dropped.length > 1) {
              setError('Please upload one recording at a time.');
              return;
            }
            if (dropped[0]) selectFile(dropped[0]);
          }}
        >
          <UploadIcon className="dropzone__icon" />
          <p className="dropzone__title">Drag and drop her cooking video or voice note</p>
          <p className="dropzone__sub">
            or <span className="dropzone__browse">browse your files</span>
          </p>
          <input
            ref={inputRef}
            type="file"
            accept={ACCEPT}
            style={{ display: 'none' }}
            onChange={(e) => {
              if (e.target.files?.[0]) selectFile(e.target.files[0]);
            }}
          />
        </div>
      ) : (
        <div className="preview">
          {mediaKind === 'video' ? (
            <div className="preview__frame">
              <video src={previewUrl} controls playsInline />
            </div>
          ) : (
            <div className="preview__audio">
              <audio src={previewUrl} controls />
            </div>
          )}

          <div className="preview__meta">
            <span className="preview__name">{file.name}</span>
            <span className="preview__details">
              {mediaKind === 'audio' ? 'Voice recording' : 'Cooking video'} • {formatSize(file.size)}
            </span>
          </div>

          <div className="uploader__actions">
            {status === 'selected' && (
              <button type="button" className="btn btn--primary" onClick={handleUpload}>
                Upload Recording <Arrow />
              </button>
            )}

            {status === 'uploading' && (
              <button type="button" className="btn btn--primary" disabled>
                <span className="spinner" aria-hidden="true" /> Uploading…
              </button>
            )}

            {uploadedAsset && mediaKind === 'audio' && status !== 'completed' && (
              <button
                type="button"
                className="btn btn--primary"
                onClick={() => handleTranscribeAudio(uploadedAsset.asset_id)}
                disabled={status === 'transcribing'}
              >
                {status === 'transcribing' ? 'Transcribing…' : 'Transcribe Voice Note'} <Arrow />
              </button>
            )}

            {uploadedAsset && (
              <button type="button" className="btn btn--primary" onClick={handleContinueToCreate}>
                Use in Create Recipe <Arrow />
              </button>
            )}

            {status === 'failed' && !uploadedAsset && (
              <button type="button" className="btn btn--primary" onClick={handleUpload}>
                Retry Upload
              </button>
            )}

            <button type="button" className="btn btn--outline" onClick={reset}>
              Choose Another File
            </button>
          </div>
        </div>
      )}

      {uploadedAsset && (
        <div className="ed-notice ed-notice--success">
          <div className="ed-notice__title">Recording saved</div>
          <p className="ed-help">
            Reference: <code>{assetRef}</code> ({isS3 ? 'Private S3 bucket' : 'Local storage'}).
          </p>
        </div>
      )}

      {transcriptResult?.transcript_text && (
        <div className="ed-notice">
          <div className="ed-notice__title">Spoken Recipe Captured</div>
          <p style={{ whiteSpace: 'pre-wrap' }}>{transcriptResult.transcript_text}</p>
        </div>
      )}

      {error && <p className="field-error" role="alert">{error}</p>}
    </div>
  );
}

export default function UploadSection() {
  return (
    <section id="share" className="share section">
      <div className="container share__grid">
        <div className="share__intro">
          <Reveal as="p" className="label">Upload Recording</Reveal>
          <Reveal as="h2" className="h2 share__title" delay={0.1}>
            Share a recipe in <em>her own words.</em>
          </Reveal>
          <Reveal className="share__copy" delay={0.2}>
            <p className="lead">
              Upload a cooking video or voice note from someone you love. Keep her story safe,
              or bring the recording straight into Create Recipe.
            </p>
            <ul className="share__tips">
              <li>Film one dish or record a voice walkthrough from start to finish.</li>
              <li>Stay close enough to hear Punjabi, Hindi, or English instructions clearly.</li>
              <li>
                Prefer speaking directly? Use{' '}
                <Link to="/create" style={{ textDecoration: 'underline', color: 'var(--gold)' }}>
                  Create Recipe
                </Link>{' '}
                with Wispr Flow live dictation.
              </li>
            </ul>
          </Reveal>
        </div>

        <Reveal delay={0.15}>
          <Uploader />
        </Reveal>
      </div>
    </section>
  );
}
