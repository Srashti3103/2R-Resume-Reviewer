import { useCallback, useRef, useState } from 'react';
import markup from '../exports/resume_upload.html?raw';
import { uploadResume } from '../api/resumes.js';
import { ApiError } from '../api/client.js';
import { useAuth } from '../context/AuthContext.jsx';
import StitchScreen from '../components/StitchScreen.jsx';

const MAX_RESUME_SIZE_BYTES = 10 * 1024 * 1024;

function uploadErrorMessage(error) {
  if (!(error instanceof ApiError)) return 'The resume could not be uploaded. Please try again.';
  if (error.status === 400 || error.status === 415 || error.status === 422) {
    return 'SmartHire could not read this file. Choose a valid, text-selectable PDF or DOCX resume.';
  }
  if (error.status === 413) return 'This file exceeds the 10 MB upload limit.';
  if (error.status === 401) return 'Your session has expired. Please sign in again before uploading.';
  return error.message;
}

export default function ResumeUploadPage() {
  const { accessToken } = useAuth();
  const [selectedFile, setSelectedFile] = useState(null);
  const [isUploading, setIsUploading] = useState(false);
  const [feedback, setFeedback] = useState(null);
  const uploadPending = useRef(false);

  const handleFileSelected = useCallback((file) => {
    setSelectedFile(file);
    setFeedback(null);
  }, []);

  const handleUpload = useCallback(async () => {
    if (uploadPending.current) return;
    if (!selectedFile) {
      setFeedback({ kind: 'error', text: 'Choose a PDF or DOCX resume first.' });
      return;
    }
    if (!/\.(pdf|docx)$/i.test(selectedFile.name)) {
      setFeedback({ kind: 'error', text: 'Choose a PDF or DOCX resume.' });
      return;
    }
    if (selectedFile.size > MAX_RESUME_SIZE_BYTES) {
      setFeedback({ kind: 'error', text: 'This file exceeds the 10 MB upload limit.' });
      return;
    }
    if (!accessToken) {
      setFeedback({ kind: 'error', text: 'Your session has expired. Please sign in again before uploading.' });
      return;
    }

    uploadPending.current = true;
    setIsUploading(true);
    setFeedback(null);
    try {
      const savedResume = await uploadResume(selectedFile, accessToken);
      const filename = savedResume?.filename || selectedFile.name;
      setFeedback({ kind: 'success', text: `${filename} was uploaded successfully.` });
    } catch (error) {
      setFeedback({ kind: 'error', text: uploadErrorMessage(error) });
    } finally {
      uploadPending.current = false;
      setIsUploading(false);
    }
  }, [accessToken, selectedFile]);

  return (
    <StitchScreen
      source={markup}
      screen="upload"
      onResumeFileSelected={handleFileSelected}
      onResumeUpload={handleUpload}
      isResumeUploading={isUploading}
      hasResumeFile={Boolean(selectedFile)}
      uploadFeedback={feedback}
    />
  );
}
