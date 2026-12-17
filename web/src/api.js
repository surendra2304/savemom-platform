const BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000'
let token = localStorage.getItem('access_token')
export const setToken = t => { token = t; t ? localStorage.setItem('access_token', t) : localStorage.removeItem('access_token') }
export const getToken = () => token
export async function api(path, opts = {}) {
  const r = await fetch(BASE + path, {
    method: opts.method || 'GET',
    headers: { 'Content-Type': 'application/json', ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: opts.body ? JSON.stringify(opts.body) : undefined,
  })
  const text = await r.text()
  let data; try { data = JSON.parse(text) } catch { data = text }
  if (!r.ok) throw new Error((data && data.detail) || `HTTP ${r.status}`)
  return data
}
export { BASE }
