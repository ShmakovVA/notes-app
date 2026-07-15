import { useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import ReactMarkdown from 'react-markdown';
import { api } from '../api.js';
import { useLang } from '../i18n.jsx';

export default function PublicNote() {
  const { token } = useParams();
  const { t } = useLang();
  const [note, setNote] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    api.getPublicNote(token).then(setNote).catch((err) => setError(err.message));
  }, [token]);

  if (error) {
    return (
      <div className="public-note">
        <p className="error">{t('share.notFound')}</p>
      </div>
    );
  }

  if (!note) return null;

  return (
    <div className="public-note">
      <p className="settings-hint">{t('share.readOnlyHint')}</p>
      <h1>{note.title}</h1>
      {note.note_date && <p className="settings-hint">📅 {note.note_date}</p>}
      {note.tags?.length > 0 && (
        <p className="settings-hint">
          🏷 {note.tags.join(', ')}
        </p>
      )}
      <div className="preview">
        <ReactMarkdown>{note.content}</ReactMarkdown>
      </div>
    </div>
  );
}