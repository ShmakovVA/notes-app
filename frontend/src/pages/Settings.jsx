import { useCallback, useEffect, useState } from 'react';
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

  const [tg, setTg] = useState(null);
  const [tgError, setTgError] = useState(null);
  const [tgLink, setTgLink] = useState(null);

  const browserTz = Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC';
  const tzList =
    typeof Intl.supportedValuesOf === 'function'
      ? Intl.supportedValuesOf('timeZone')
      : [browserTz, 'UTC'];

  const loadTelegram = useCallback(async () => {
    setTgError(null);
    try {
      let status = await api.telegramStatus();
      // Auto-detect the user's timezone on first link so reminders fire by their local date.
      if (status.linked && !status.timezone) {
        try {
          status = await api.setTelegramTimezone(browserTz);
        } catch {
          // keep the unset status; the selector still lets them pick manually
        }
      }
      setTg(status);
    } catch (err) {
      setTgError(err.message);
    }
  }, [browserTz]);

  useEffect(() => {
    loadTelegram();
  }, [loadTelegram]);

  const connectTelegram = async () => {
    setTgError(null);
    try {
      const { link } = await api.connectTelegram();
      setTgLink(link);
      window.open(link, '_blank', 'noopener');
    } catch (err) {
      setTgError(err.message);
    }
  };

  const toggleNotifications = async (enabled) => {
    setTgError(null);
    try {
      setTg(await api.setTelegramNotifications(enabled));
    } catch (err) {
      setTgError(err.message);
    }
  };

  const changeTimezone = async (tz) => {
    setTgError(null);
    try {
      setTg(await api.setTelegramTimezone(tz));
    } catch (err) {
      setTgError(err.message);
    }
  };

  const unlinkTelegram = async () => {
    setTgError(null);
    setTgLink(null);
    try {
      await api.unlinkTelegram();
      await loadTelegram();
    } catch (err) {
      setTgError(err.message);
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

  return (
    <div className="settings-page">
      <h1>{t('settings.title')}</h1>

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
        <h2>{t('settings.telegramTitle')}</h2>
        <p className="settings-hint">{t('settings.telegramHint')}</p>
        {tgError && <div className="error">{tgError}</div>}
        {tg && (
          <>
            <p>
              {tg.linked ? `✅ ${t('settings.telegramLinked')}` : `⚪ ${t('settings.telegramNotLinked')}`}
            </p>
            {tg.linked ? (
              <>
                <label className="settings-toggle">
                  <input
                    type="checkbox"
                    checked={tg.notifications_enabled}
                    onChange={(e) => toggleNotifications(e.target.checked)}
                  />
                  {t('settings.telegramEnabled')}
                </label>
                <label className="settings-toggle">
                  {t('settings.telegramTimezone')}
                  <select
                    value={tg.timezone || browserTz}
                    onChange={(e) => changeTimezone(e.target.value)}
                  >
                    {tzList.map((z) => (
                      <option key={z} value={z}>{z}</option>
                    ))}
                  </select>
                </label>
                <p className="settings-hint">{t('settings.telegramTimezoneHint')}</p>
                <button type="button" className="btn btn-ghost" onClick={unlinkTelegram}>
                  {t('settings.telegramDisconnect')}
                </button>
              </>
            ) : (
              <>
                <button type="button" className="btn btn-primary" onClick={connectTelegram}>
                  {t('settings.telegramConnect')}
                </button>
                {tgLink && (
                  <p className="settings-hint">
                    {t('settings.telegramConnectHint')}{' '}
                    <a href={tgLink} target="_blank" rel="noopener noreferrer">{tgLink}</a>
                    <br />
                    <button type="button" className="btn btn-ghost" onClick={loadTelegram}>
                      {t('settings.telegramRefresh')}
                    </button>
                  </p>
                )}
              </>
            )}
          </>
        )}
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
