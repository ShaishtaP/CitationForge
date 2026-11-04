// All calls to the backend go through this file.
// In development VITE_API_URL is empty, so "/api/..." goes through the Vite proxy.
// In production (Vercel) we set VITE_API_URL to the Render server's URL.
const API_URL = import.meta.env.VITE_API_URL || ''

export async function getHealth() {
  const res = await fetch(`${API_URL}/api/health`)
  if (!res.ok) throw new Error(`Server responded with ${res.status}`)
  return res.json()
}
