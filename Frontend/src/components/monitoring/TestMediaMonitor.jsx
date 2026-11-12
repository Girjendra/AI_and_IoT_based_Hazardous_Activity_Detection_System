import { FileVideo, Image, RotateCcw, UploadCloud } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import DetectionResultPanel from './DetectionResultPanel'

const acceptedMedia = {
  image: {
    extensions: ['jpg', 'jpeg', 'png'],
    accept: 'image/jpeg,image/png',
    label: 'Image',
  },
  video: {
    extensions: ['mp4', 'avi', 'mov'],
    accept: 'video/mp4,video/x-msvideo,video/quicktime',
    label: 'Video',
  },
}

function formatFileSize(bytes) {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

function TestMediaMonitor() {
  const [mediaType, setMediaType] = useState('image')
  const [selectedFile, setSelectedFile] = useState(null)
  const [previewUrl, setPreviewUrl] = useState('')
  const [fileError, setFileError] = useState('')
  const [inferenceMessage, setInferenceMessage] = useState('')
  const inputRef = useRef(null)
  const mediaConfig = acceptedMedia[mediaType]

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl)
    }
  }, [previewUrl])

  const resetSelection = () => {
    setSelectedFile(null)
    setPreviewUrl('')
    setFileError('')
    setInferenceMessage('')
    if (inputRef.current) inputRef.current.value = ''
  }

  const handleFile = (file) => {
    if (!file) return

    const extension = file.name.split('.').pop()?.toLowerCase()
    if (!extension || !mediaConfig.extensions.includes(extension)) {
      resetSelection()
      setFileError(
        `Unsupported file. Choose a ${mediaConfig.label.toLowerCase()} with one of: ${mediaConfig.extensions.join(', ')}.`,
      )
      return
    }

    setSelectedFile(file)
    setPreviewUrl(URL.createObjectURL(file))
    setFileError('')
    setInferenceMessage('')
  }

  const handleInference = () => {
    setInferenceMessage(
      'Inference is unavailable until the Flask backend is connected. No model was executed.',
    )
  }

  const handleMediaTypeChange = (nextMediaType) => {
    if (nextMediaType === mediaType) return
    resetSelection()
    setMediaType(nextMediaType)
  }

  return (
    <div className="monitoring-workspace">
      <section className="monitoring-panel media-upload-panel">
        <div className="monitoring-panel-heading">
          <div>
            <p className="eyebrow">Local preview</p>
            <h2>Test {mediaConfig.label.toLowerCase()}</h2>
          </div>
          <span className="pending-badge"><i />Inference pending</span>
        </div>
        <div className="media-type-switcher" role="group" aria-label="Test media type">
          <button
            className={mediaType === 'image' ? 'active' : ''}
            type="button"
            onClick={() => handleMediaTypeChange('image')}
          >
            Image
          </button>
          <button
            className={mediaType === 'video' ? 'active' : ''}
            type="button"
            onClick={() => handleMediaTypeChange('video')}
          >
            Video
          </button>
        </div>
        <input
          ref={inputRef}
          className="visually-hidden"
          type="file"
          accept={mediaConfig.accept}
          onChange={(event) => handleFile(event.target.files?.[0])}
        />
        {selectedFile ? (
          <div className="media-preview-wrap">
            {mediaType === 'image' ? (
              <img className="media-preview" src={previewUrl} alt={`Selected ${mediaConfig.label.toLowerCase()} preview`} />
            ) : (
              <video className="media-preview" src={previewUrl} controls preload="metadata">
                <track kind="captions" />
                Your browser does not support video previews.
              </video>
            )}
          </div>
        ) : (
          <button className="upload-dropzone" type="button" onClick={() => inputRef.current?.click()}>
            {mediaType === 'image' ? <Image size={28} /> : <FileVideo size={28} />}
            <strong>Choose a {mediaConfig.label.toLowerCase()} file</strong>
            <span>Supported: {mediaConfig.extensions.join(', ').toUpperCase()}</span>
            <span className="upload-link"><UploadCloud size={14} /> Browse files</span>
          </button>
        )}
        {selectedFile && (
          <div className="selected-file">
            <div>
              <strong>{selectedFile.name}</strong>
              <span>{formatFileSize(selectedFile.size)}</span>
            </div>
            <button type="button" onClick={resetSelection} aria-label="Remove selected file" title="Remove selected file">
              <RotateCcw size={16} />
            </button>
          </div>
        )}
        {fileError && <p className="upload-error" role="alert">{fileError}</p>}
        <div className="media-actions">
          <button className="monitoring-primary-action" type="button" onClick={handleInference} disabled={!selectedFile}>
            Run inference
          </button>
          {selectedFile && (
            <button className="monitoring-secondary-action" type="button" onClick={resetSelection}>
              Reset
            </button>
          )}
        </div>
        {inferenceMessage && <p className="inference-message" role="status">{inferenceMessage}</p>}
      </section>

      <DetectionResultPanel />
    </div>
  )
}

export default TestMediaMonitor
