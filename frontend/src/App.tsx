import { useState } from 'react'
import { searchTitles, SearchResultItem } from './api/search'
import { SearchBar } from './components/SearchBar'
import { ResultCard } from './components/ResultCard'

export default function App() {
  const [results, setResults] = useState<SearchResultItem[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [searched, setSearched] = useState(false)

  async function handleSearch(query: string) {
    setLoading(true)
    setError(null)
    try {
      const response = await searchTitles(query)
      setResults(response.results)
      setSearched(true)
    } catch (err) {
      setError(err instanceof Error ? err.message : '検索に失敗しました')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="app">
      <h1>StreamFinder</h1>
      <p className="subtitle">映画・ドラマがどのサブスクで観られるか検索できます</p>
      <SearchBar onSearch={handleSearch} loading={loading} />

      {error && <p className="error">{error}</p>}

      {searched && !loading && results.length === 0 && !error && (
        <p className="no-results">見つかりませんでした</p>
      )}

      <div className="results">
        {results.map((item) => (
          <ResultCard key={`${item.media_type}-${item.id}`} item={item} />
        ))}
      </div>

      <footer className="attribution">
        <p>This product uses the TMDB API but is not endorsed or certified by TMDB.</p>
        <p>
          作品の情報は <a href="https://www.themoviedb.org/">TMDB</a>、配信サービスの情報は{' '}
          <a href="https://www.justwatch.com/">JustWatch</a> による
        </p>
      </footer>
    </div>
  )
}
