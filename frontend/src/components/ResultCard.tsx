import { useState } from 'react'
import { SearchResultItem } from '../api/search'

const POSTER_BASE_URL = 'https://image.tmdb.org/t/p/w154'
const LOGO_BASE_URL = 'https://image.tmdb.org/t/p/w45'

const PROVIDER_COLORS: [string, string][] = [
  ['netflix', '#E50914'],
  ['prime video', '#00A8E1'],
  ['amazon', '#00A8E1'],
  ['disney', '#1E88E5'],
  ['hulu', '#1CE783'],
  ['hbo', '#A855F7'],
  ['u-next', '#FF3EA5'],
  ['unext', '#FF3EA5'],
  ['paramount', '#2E86FF'],
  ['abema', '#00C4B4'],
  ['fod', '#FF6B4D'],
  ['youtube', '#FF4D4D'],
  ['google play', '#4285F4'],
  ['apple tv', '#AAAAAA'],
]
const DEFAULT_PROVIDER_COLOR = '#8a8f98'
// 最初に見せる配信サービスの数。残りは「+N」で開く
const VISIBLE_PROVIDERS = 5

function getProviderColor(providerName: string): string {
  const lower = providerName.toLowerCase()
  const match = PROVIDER_COLORS.find(([key]) => lower.includes(key))
  return match ? match[1] : DEFAULT_PROVIDER_COLOR
}

export function ResultCard({ item }: { item: SearchResultItem }) {
  const year = item.release_date?.slice(0, 4)
  const [expanded, setExpanded] = useState(false)
  const providers = expanded ? item.providers : item.providers.slice(0, VISIBLE_PROVIDERS)
  const hiddenCount = item.providers.length - providers.length

  return (
    <div className="result-card">
      {item.poster_path ? (
        <img
          className="poster"
          src={`${POSTER_BASE_URL}${item.poster_path}`}
          alt={item.title}
        />
      ) : (
        <div className="poster poster-placeholder">No Image</div>
      )}
      <div className="result-info">
        <h3>{item.title}</h3>
        <div className="meta">
          <span className="media-type">{item.media_type === 'tv' ? 'TV' : '映画'}</span>
          {year && <span className="year">{year}</span>}
        </div>
        {item.providers.length > 0 ? (
          <div className="providers">
            {providers.map((p) => {
              const color = getProviderColor(p.provider_name)
              return (
                <span
                  key={p.provider_id}
                  className="provider-badge"
                  style={{ borderLeftColor: color }}
                >
                  {p.logo_path && (
                    <img src={`${LOGO_BASE_URL}${p.logo_path}`} alt="" />
                  )}
                  {p.provider_name}
                </span>
              )
            })}
            {hiddenCount > 0 && (
              <button type="button" className="more-providers" onClick={() => setExpanded(true)}>
                +{hiddenCount}
              </button>
            )}
          </div>
        ) : (
          <p className="no-providers">配信中のサブスクは見つかりませんでした</p>
        )}
      </div>
    </div>
  )
}
