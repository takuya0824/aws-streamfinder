import { FormEvent, useState } from 'react'

interface Props {
  onSearch: (query: string) => void
  loading: boolean
}

export function SearchBar({ onSearch, loading }: Props) {
  const [query, setQuery] = useState('')

  function handleSubmit(e: FormEvent) {
    e.preventDefault()
    const trimmed = query.trim()
    if (trimmed) {
      onSearch(trimmed)
    }
  }

  return (
    <form className="search-bar" onSubmit={handleSubmit}>
      <input
        type="text"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        placeholder="映画・ドラマのタイトルを検索"
      />
      <button type="submit" disabled={loading || query.trim() === ''}>
        {loading ? '検索中...' : '検索'}
      </button>
    </form>
  )
}
