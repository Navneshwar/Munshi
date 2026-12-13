// Colour themes picked in Settings. Kept per device in the browser, like the voice choices.
export const themes = [
  { id: 'forest', name: 'Forest green', brand: '#21563D', tint: '#EAF3EC' },
  { id: 'ocean', name: 'Ocean blue', brand: '#1D4E89', tint: '#E8F0FA' },
  { id: 'peacock', name: 'Peacock teal', brand: '#0F5E66', tint: '#E3F2F3' },
  { id: 'marigold', name: 'Marigold', brand: '#9A4A00', tint: '#FDF1E3' },
  { id: 'kumkum', name: 'Kumkum red', brand: '#8E1B2E', tint: '#FBEAEC' },
  { id: 'plum', name: 'Plum', brand: '#6B2D5C', tint: '#F5EAF2' },
  { id: 'slate', name: 'Slate grey', brand: '#2F3E4E', tint: '#ECEFF3' },
] as const

export type ThemeId = typeof themes[number]['id']
const KEY = 'munshi.theme'

export function getTheme(): ThemeId {
  try { const saved = localStorage.getItem(KEY); return themes.some(theme => theme.id === saved) ? saved as ThemeId : 'forest' }
  catch { return 'forest' }
}

export function applyTheme(id: ThemeId) {
  document.documentElement.dataset.theme = id
  try { localStorage.setItem(KEY, id) } catch { /* private mode: lasts for this visit */ }
}
