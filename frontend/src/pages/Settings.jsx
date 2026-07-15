import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../api.js';
import { clearToken } from '../auth.js';
import { useLang } from '../i18n.jsx';

export default function Settings() {
  const { t } = useLang();
  const navigate = useNavigate();

  const [currentPw, setCurrentPw] = useState('');
  const [newPw, setNewPw] = useState('');
  const [pwError, setPwError] = useState(null);
  const [pwOk, setPwOk] = useState(false);

  const [deletePw, setDeletePw] = useState('');
  const [deleteError, setDeleteError] = useState(null);

  const [settings, setSettings] = useState(null);
  const [linkCode, setLinkCode] = useState(null);
  const [linkError, setLinkError] = useState(null);
  const [linkSuccess, setLinkSuccess] = useState(false);
  const [exportError, setExportError] = useState(null);
  const pollRef = useRef(null);

  useEffect(() => {
    api.getSettings().then(setSettings).catch(() => {});
    return () => {
      if (pollRef.current) clearInterval(pollRef.current);
    };
  }, []);

  const browserTz = typeof Intl !== 'undefined' && Intl.DateTimeFormat
    ? Intl.DateTimeFormat().resolvedOptions().timeZone
    : 'UTC';

  const baseOptions = typeof Intl !== 'undefined' && Intl.supportedValuesOf
    ? Intl.supportedValuesOf('timeZone')
    : ['UTC', 'Europe/Moscow', 'Europe/Paris', 'America/New_York', 'Asia/Tokyo'];
  const timezoneOptions = settings?.timezone && !baseOptions.includes(settings.timezone)
    ? [settings.timezone, ...baseOptions]
    : baseOptions;

  const handleConnect = async () => {
    if (pollRef.current) { clearInterval(pollRef.current); pollRef.current = null; }
    setLinkError(null);
    setLinkCode(null);
    setLinkSuccess(false);
    try {
      if (settings && settings.timezone === 'UTC') {
        const updated = await api.patchSettings({ timezone: browserTz });
        setSettings(updated);
      }
      const code = await api.createTelegramLinkCode();
      setLinkCode(code);
      pollRef.current = setInterval(async () => {
        try {
          const s = await api.getSettings();
          setSettings(s);
          if (s.telegram_linked) {
            clearInterval(pollRef.current);
            pollRef.current = null;
            setLinkSuccess(true);
          }
        } catch { /* ignore polling errors */ }
      }, 3000);
    } catch (err) {
      setLinkError(err.message);
    }
  };

  const handleDisconnect = async () => {
    try {
      await api.unlinkTelegram();
      const s = await api.getSettings();
      setSettings(s);
      setLinkCode(null);
      setLinkSuccess(false);
    } catch (err) {
      setLinkError(err.message);
    }
  };

  const handleNotifyChange = async (e) => {
    const checked = e.target.checked;
    try {
      const updated = await api.patchSettings({ notifications_enabled: checked });
      setSettings(updated);
    } catch (err) {
      setLinkError(err.message);
    }
  };

  const handleTimezoneChange = async (e) => {
    const tz = e.target.value;
    try {
      const updated = await api.patchSettings({ timezone: tz });
      setSettings(updated);
    } catch (err) {
      setLinkError(err.message);
    }
  };

  const changePassword = async (e) => {
    e.preventDefault();
    setPwError(null);
    setPwOk(false);
    try {
      await api.changePassword(currentPw, newPw);
      setPwOk(true);
      setCurrentPw('');
      setNewPw('');
    } catch (err) {
      setPwError(err.message);
    }
  };

  const deleteAccount = async (e) => {
    e.preventDefault();
    setDeleteError(null);
    if (!window.confirm(t('settings.confirmDelete'))) return;
    try {
      await api.deleteAccount(deletePw);
      clearToken();
      navigate('/login', { replace: true });
    } catch (err) {
      setDeleteError(err.message);
    }
  };

  const handleExportAll = async () => {
    setExportError(null);
    try {
      await api.exportAllNotes();
    } catch (err) {
      setExportError(err.message);
    }
  };

  const botConfigured = settings && settings.bot_username !== null;

  return (
    <div className="settings-page">
      <h1>{t('settings.title')}</h1>

      {settings && (
        <section className="settings-card">
          <h2>{t('settings.telegram.title')}</h2>

          {!botConfigured && (
            <p className="settings-hint">{t('settings.telegram.botNotConfigured')}</p>
          )}

          {botConfigured && !settings.telegram_linked && !linkCode && (
            <div>
              <p className="settings-hint">{t('settings.telegram.statusNotLinked')}</p>
              <button className="btn btn-primary" onClick={handleConnect}>
                {t('settings.telegram.connect')}
              </button>
              {linkError && <div className="error">{linkError}</div>}
            </div>
          )}

          {botConfigured && !settings.telegram_linked && linkCode && !linkSuccess && (
            <div>
              <p>{t('settings.telegram.connectInstructions')}</p>
              <p>
                <a href={linkCode.deep_link} target="_blank" rel="noreferrer">
                  {linkCode.deep_link}
                </a>
              </p>
              <p>
                {t('settings.telegram.codeLabel')} <code>/start {linkCode.code}</code>
              </p>
              {linkError && <div className="error">{linkError}</div>}
              <p className="settings-hint">{t('settings.telegram.waitingForLink')}</p>
            </div>
          )}

          {botConfigured && !settings.telegram_linked && linkCode && linkSuccess && (
            <div className="success">{t('settings.telegram.linkedSuccess')}</div>
          )}

          {botConfigured && settings.telegram_linked && (
            <div>
              <p className="success">{t('settings.telegram.statusLinked')}</p>
              <label className="settings-toggle">
                <input
                  type="checkbox"
                  checked={settings.notifications_enabled}
                  onChange={handleNotifyChange}
                />
                {t('settings.telegram.notificationsLabel')}
              </label>
              <p>
                <label>
                  {t('settings.telegram.timezoneLabel')}{' '}
                  <select value={settings.timezone} onChange={handleTimezoneChange}>
                    {timezoneOptions.map((tz) => (
                      <option key={tz} value={tz}>{tz}</option>
                    ))}
                  </select>
                </label>
              </p>
              <button className="btn btn-danger" onClick={handleDisconnect}>
                {t('settings.telegram.disconnect')}
              </button>
              {linkError && <div className="error">{linkError}</div>}
            </div>
          )}

          {botConfigured && !settings.telegram_linked && !linkCode && (
            <div>
              <p>
                <label>
                  {t('settings.telegram.timezoneLabel')}{' '}
                  <select value={settings.timezone} onChange={handleTimezoneChange}>
                    {timezoneOptions.map((tz) => (
                      <option key={tz} value={tz}>{tz}</option>
                    ))}
                  </select>
                </label>
              </p>
            </div>
          )}
        </section>
      )}

      <section className="settings-card">
        <h2>{t('settings.changePasswordTitle')}</h2>
        <form onSubmit={changePassword}>
          <label>
            {t('settings.currentPassword')}
            <input
              type="password"
              value={currentPw}
              onChange={(e) => setCurrentPw(e.target.value)}
              required
              autoComplete="current-password"
            />
          </label>
          <label>
            {t('settings.newPassword')}
            <input
              type="password"
              value={newPw}
              onChange={(e) => setNewPw(e.target.value)}
              required
              minLength={6}
              autoComplete="new-password"
            />
          </label>
          {pwError && <div className="error">{pwError}</div>}
          {pwOk && <div className="success">{t('settings.passwordChanged')}</div>}
          <button type="submit" className="btn btn-primary">{t('settings.submit')}</button>
        </form>
      </section>

      <section className="settings-card">
        <h2>{t('settings.export.title')}</h2>
        <p className="settings-hint">{t('settings.export.hint')}</p>
        <button className="btn btn-primary" onClick={handleExportAll}>
          {t('settings.export.allButton')}
        </button>
        {exportError && <div className="error">{exportError}</div>}
      </section>

      <section className="settings-card danger">
        <h2>{t('settings.dangerZone')}</h2>
        <h3>{t('settings.deleteAccountTitle')}</h3>
        <p className="settings-hint">{t('settings.deleteAccountHint')}</p>
        <form onSubmit={deleteAccount}>
          <label>
            {t('settings.confirmPassword')}
            <input
              type="password"
              value={deletePw}
              onChange={(e) => setDeletePw(e.target.value)}
              required
              autoComplete="current-password"
            />
          </label>
          {deleteError && <div className="error">{deleteError}</div>}
          <button type="submit" className="btn btn-danger">{t('settings.deleteAccount')}</button>
        </form>
      </section>
    </div>
  );
}
