import { useEffect, useState } from 'react'

// Tiny hash router: "#/tools/live/scan_secrets" -> { page: "tools", param: "live/scan_secrets" }.
// Hash URLs work with the Vite dev server and need no extra dependency.
export function useRoute() {
  const [hash, setHash] = useState(location.hash)
  useEffect(() => {
    const onChange = () => setHash(location.hash)
    addEventListener('hashchange', onChange)
    return () => removeEventListener('hashchange', onChange)
  }, [])
  const [page = 'home', ...rest] = hash.replace(/^#\/?/, '').split('/').filter(Boolean)
  return { page, param: rest.length ? decodeURIComponent(rest.join('/')) : undefined }
}

export function go(path) {
  location.hash = path
}
