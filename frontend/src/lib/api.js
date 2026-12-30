let csrf = ''
let onSignedOut = () => {}

export const setCsrf = (token) => { if (token) csrf = token }
export const whenSignedOut = (fn) => { onSignedOut = fn }

export class ApiError extends Error {
  constructor(message, fields = {}, status = 0) {
    super(message)
    this.fields = fields
    this.status = status
  }
}

export async function api(path, { method = 'GET', body } = {}) {
  const headers = { Accept: 'application/json' }
  if (method !== 'GET') headers['X-CSRFToken'] = csrf
  if (body && !(body instanceof FormData)) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(body)
  }
  let response
  try {
    response = await fetch(`/api/${path}`, { method, body, headers, credentials: 'same-origin' })
  } catch {
    throw new ApiError("Can't reach the app. Check that the computer running it is on and your Wi-Fi is connected, then try again.")
  }
  if (response.status === 204) return null
  const data = await response.json().catch(() => null)
  if (response.ok) return data
  if (response.status === 401 && path !== 'login/') onSignedOut()
  throw new ApiError(data?.detail || 'Something went wrong on the server. Nothing was saved.', data?.fields || {}, response.status)
}

/** Sends a form as multipart only when it carries a photo. */
export function withPhoto(values, photoField) {
  const photo = values[photoField]
  if (!(photo instanceof Blob)) {
    const rest = { ...values }
    if (photo !== null) delete rest[photoField] // null means "remove the photo"
    return rest
  }
  const form = new FormData()
  for (const [key, value] of Object.entries(values)) {
    if (value === undefined || value === null) continue
    if (key === photoField) form.append(key, value, 'photo.jpg')
    else form.append(key, value)
  }
  return form
}
