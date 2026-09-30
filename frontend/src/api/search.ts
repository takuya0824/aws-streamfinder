// Nullish coalescing (not ||): an explicitly empty VITE_API_BASE_URL means
// "same origin" (relative /api/... paths, routed by CloudFront in prod),
// which must NOT fall back to the localhost default.
const API_BASE_URL = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'

export interface Provider {
  provider_id: number
  provider_name: string
  logo_path: string | null
}

export interface SearchResultItem {
  id: number
  media_type: string
  title: string
  poster_path: string | null
  release_date: string | null
  providers: Provider[]
}

export interface SearchResponse {
  query: string
  region: string
  results: SearchResultItem[]
}

export async function searchTitles(query: string): Promise<SearchResponse> {
  const url = `${API_BASE_URL}/api/search?query=${encodeURIComponent(query)}`
  const res = await fetch(url)
  if (!res.ok) {
    throw new Error(`検索に失敗しました (status: ${res.status})`)
  }
  return res.json()
}
