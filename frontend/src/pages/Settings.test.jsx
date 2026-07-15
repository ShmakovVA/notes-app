import { describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';

import { LangProvider } from '../i18n.jsx';
import Settings from './Settings.jsx';

const mockApi = vi.hoisted(() => ({
  getSettings: vi.fn(),
  patchSettings: vi.fn(),
  createTelegramLinkCode: vi.fn(),
  unlinkTelegram: vi.fn(),
  changePassword: vi.fn(),
  deleteAccount: vi.fn(),
}));

vi.mock('../api.js', () => ({ api: mockApi }));

function renderSettings() {
  return render(
    <MemoryRouter>
      <LangProvider>
        <Settings />
      </LangProvider>
    </MemoryRouter>
  );
}

describe('Settings Telegram card', () => {
  it('shows Connect button when bot is configured and not linked', async () => {
    mockApi.getSettings.mockResolvedValue({
      telegram_linked: false,
      notifications_enabled: false,
      timezone: 'UTC',
      bot_username: 'test_bot',
    });
    mockApi.patchSettings.mockResolvedValue({
      telegram_linked: false,
      notifications_enabled: false,
      timezone: 'America/New_York',
      bot_username: 'test_bot',
    });
    mockApi.createTelegramLinkCode.mockResolvedValue({
      code: 'abc123',
      deep_link: 'https://t.me/test_bot?start=abc123',
      expires_at: '2026-07-15T12:00:00Z',
    });

    renderSettings();

    expect(await screen.findByText('Connect Telegram')).toBeInTheDocument();

    const user = userEvent.setup();
    await user.click(screen.getByText('Connect Telegram'));

    await waitFor(() => {
      expect(mockApi.createTelegramLinkCode).toHaveBeenCalled();
    });

    expect(await screen.findByText('https://t.me/test_bot?start=abc123')).toBeInTheDocument();
    expect(screen.getByText('/start abc123')).toBeInTheDocument();
  });

  it('shows botNotConfigured hint when bot_username is null', async () => {
    mockApi.getSettings.mockResolvedValue({
      telegram_linked: false,
      notifications_enabled: false,
      timezone: 'UTC',
      bot_username: null,
    });

    renderSettings();

    expect(
      await screen.findByText('Telegram bot is not configured by the server.')
    ).toBeInTheDocument();
    expect(screen.queryByText('Connect Telegram')).not.toBeInTheDocument();
  });

  it('shows Disconnect and checkbox when linked', async () => {
    mockApi.getSettings.mockResolvedValue({
      telegram_linked: true,
      notifications_enabled: true,
      timezone: 'Europe/Paris',
      bot_username: 'test_bot',
    });

    renderSettings();

    expect(await screen.findByText('Disconnect')).toBeInTheDocument();
    expect(
      screen.getByText('Send reminders via Telegram')
    ).toBeInTheDocument();
    expect(screen.getByText('✓ Connected to Telegram')).toBeInTheDocument();
  });
});