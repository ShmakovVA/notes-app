import { describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router-dom';

import { LangProvider } from '../i18n.jsx';
import PublicNote from './PublicNote.jsx';

const mockApi = vi.hoisted(() => ({
  getPublicNote: vi.fn(),
}));

vi.mock('../api.js', () => ({ api: mockApi }));

function renderPublicNote(token) {
  return render(
    <MemoryRouter initialEntries={[`/share/${token}`]}>
      <LangProvider>
        <Routes>
          <Route path="/share/:token" element={<PublicNote />} />
        </Routes>
      </LangProvider>
    </MemoryRouter>
  );
}

describe('PublicNote', () => {
  it('renders title and content when note is found', async () => {
    mockApi.getPublicNote.mockResolvedValue({
      title: 'Hello World',
      content: '**markdown** content',
      tags: ['test'],
      note_date: '2026-07-15',
    });

    renderPublicNote('valid-token');

    expect(await screen.findByText('Hello World')).toBeInTheDocument();
    expect(screen.getByText('This is a publicly shared note — read only.')).toBeInTheDocument();
  });

  it('shows notFound message on error', async () => {
    mockApi.getPublicNote.mockRejectedValue(new Error('404'));

    renderPublicNote('bad-token');

    expect(
      await screen.findByText('Note not found or unavailable.')
    ).toBeInTheDocument();
  });
});