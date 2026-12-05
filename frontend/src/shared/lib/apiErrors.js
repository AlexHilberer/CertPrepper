const NOT_SIGNED_IN = /authentication credentials were not provided|not authenticated|csrf/i;

/** Flatten DRF errors ({field: [message]}) into {field: message}. */
function fieldErrors(data) {
  if (!data || typeof data !== 'object' || Array.isArray(data) || data.detail) return null;
  return Object.fromEntries(Object.entries(data).map(([field, messages]) => [field, [messages].flat()[0]]));
}

/** A 401, or a 403 whose text says the person is not signed in; any other 403 is a plain permission denial. */
export function isSessionExpired(status, detail) {
  return status === 401 || (status === 403 && NOT_SIGNED_IN.test(detail ?? ''));
}

/** The JSON body of a response, or null when it is empty or not JSON. */
export async function readJson(response) {
  const text = await response.text();
  if (!text) return null;
  try {
    return JSON.parse(text);
  } catch {
    return null;
  }
}

export function failureOf(response, data, path) {
  const fields = fieldErrors(data);
  const message =
    data?.detail ?? (fields ? Object.values(fields)[0] : null) ?? `Request failed (${response.status}): ${path}`;
  const error = new Error(typeof message === 'string' ? message : `Request failed (${response.status}): ${path}`);
  error.fields = fields;
  error.status = response.status;
  return error;
}
