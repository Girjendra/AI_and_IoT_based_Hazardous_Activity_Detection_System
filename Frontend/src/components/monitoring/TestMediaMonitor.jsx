import { Download, FileVideo, Image, RotateCcw, UploadCloud } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { inferImage, inferVideo } from '../../api/inference'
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
  const [inferenceState, setInferenceState] = useState('idle')
  const [imageResult, setImageResult] = useState(null)
  const [videoResultUrl, setVideoResultUrl] = useState('')
  const [videoResultFilename, setVideoResultFilename] = useState('')
  const inputRef = useRef(null)
  const requestIdRef = useRef(0)
  const mountedRef = useRef(true)
  const mediaConfig = acceptedMedia[mediaType]

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl)
    }
  }, [previewUrl])

  useEffect(() => {
    mountedRef.current = true

    return () => {
      mountedRef.current = false
    }
  }, [])

  useEffect(() => {
    return () => {
      if (videoResultUrl) URL.revokeObjectURL(videoResultUrl)
    }
  }, [videoResultUrl])

  const clearInferenceResult = () => {
    requestIdRef.current += 1
    setInferenceState('idle')
    setInferenceMessage('')
    setImageResult(null)
    setVideoResultUrl('')
    setVideoResultFilename('')
  }

  const resetSelection = () => {
    clearInferenceResult()
    setSelectedFile(null)
    setPreviewUrl('')
    setFileError('')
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
    clearInferenceResult()
  }

  const handleInference = async () => {
    if (!selectedFile || inferenceState === 'processing') return

    const requestId = ++requestIdRef.current
    setInferenceState('processing')
    setInferenceMessage('Processing inference...')
    setFileError('')
    setImageResult(null)
    setVideoResultUrl('')
    setVideoResultFilename('')

    try {
      if (mediaType === 'image') {
        const result = await inferImage(selectedFile)
        if (!mountedRef.current || requestId !== requestIdRef.current) return
        setImageResult(result)
      } else {
        const result = await inferVideo(selectedFile)
        if (!mountedRef.current || requestId !== requestIdRef.current) return
        if (!result.blob || result.blob.size === 0) {
          throw new Error('Inference returned an empty video.')
        }
        setVideoResultFilename(result.filename)
        setVideoResultUrl(URL.createObjectURL(result.blob))
      }
      setInferenceState('success')
      setInferenceMessage('Inference completed successfully.')
    } catch (error) {
      if (!mountedRef.current || requestId !== requestIdRef.current) return
      setInferenceState('error')
      setInferenceMessage(error.message)
    }
  }

  const handleMediaTypeChange = (nextMediaType) => {
    if (nextMediaType === mediaType) return
    resetSelection()
    setMediaType(nextMediaType)
  }

  const inferenceStatus = {
    idle: 'Inference ready',
    processing: 'Inference processing',
    success: 'Inference complete',
    error: 'Inference error',
  }[inferenceState]

  return (
    <div className="monitoring-workspace">
      <section className="monitoring-panel media-upload-panel">
        <div className="monitoring-panel-heading">
          <div>
            <p className="eyebrow">Local preview</p>
            <h2>Test {mediaConfig.label.toLowerCase()}</h2>
          </div>
          <span className="pending-badge"><i />{inferenceStatus}</span>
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
          <>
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
            {imageResult?.annotated_image && (
              <div className="media-preview-wrap">
                <img className="media-preview" src={imageResult.annotated_image} alt="Annotated inference result" />
              </div>
            )}
            {videoResultUrl && (
              <>
                <div className="media-preview-wrap">
                  <video className="media-preview" src={videoResultUrl} controls preload="metadata">
                    <track kind="captions" />
                    Your browser does not support video previews.
                  </video>
                </div>
                <a
                  className="monitoring-secondary-action"
                  href={videoResultUrl}
                  download={videoResultFilename || 'annotated-video.mp4'}
                >
                  <Download size={15} /> Download annotated video
                </a>
              </>
            )}
          </>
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
          <button
            className="monitoring-primary-action"
            type="button"
            onClick={handleInference}
            disabled={!selectedFile || inferenceState === 'processing'}
          >
            {inferenceState === 'processing' ? 'Processing...' : 'Run inference'}
          </button>
          {selectedFile && (
            <button className="monitoring-secondary-action" type="button" onClick={resetSelection}>
              Reset
            </button>
          )}
        </div>
        {inferenceMessage && (
          <p className="inference-message" role={inferenceState === 'error' ? 'alert' : 'status'}>
            {inferenceMessage}
          </p>
        )}
      </section>

      <DetectionResultPanel
        mediaType={mediaType}
        inferenceState={inferenceState}
        inferenceMessage={inferenceMessage}
        imageResult={imageResult}
        videoResultUrl={videoResultUrl}
      />
    </div>
  )
}

export default TestMediaMonitor
