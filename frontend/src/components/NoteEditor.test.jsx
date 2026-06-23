import { describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

import NoteEditor from './NoteEditor.jsx';
import { LangProvider } from '../i18n.jsx';

function renderWithLang(ui) {
  return render(<LangProvider>{ui}</LangProvider>);
}

describe('NoteEditor reminder toggle', () => {
  it('disables the reminder checkbox until a date is set', () => {
    renderWithLang(<NoteEditor note={null} onSave={() => {}} />);
    expect(screen.getByRole('checkbox')).toBeDisabled();
  });

  it('includes remind in the saved payload when checked', async () => {
    const user = userEvent.setup();
    const onSave = vi.fn();
    const note = {
      id: 1,
      title: 'T',
      content: '',
      tags: [],
      note_date: '2026-06-23',
      remind: false,
    };
    renderWithLang(<NoteEditor note={note} onSave={onSave} />);

    const checkbox = screen.getByRole('checkbox');
    expect(checkbox).not.toBeDisabled();
    await user.click(checkbox);
    await user.click(screen.getByRole('button', { name: 'Save' }));

    expect(onSave).toHaveBeenCalledWith(
      expect.objectContaining({ remind: true, note_date: '2026-06-23' }),
    );
  });
});
