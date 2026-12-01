// A Map-backed stand-in for Web Storage; `data` exposes the stored entries.
export function memoryStorage(initial = {}) {
  const data = new Map(Object.entries(initial));
  return {
    data,
    get length() {
      return data.size;
    },
    key: position => [...data.keys()][position] ?? null,
    getItem: name => data.get(name) ?? null,
    setItem: (name, value) => {
      data.set(name, String(value));
    },
    removeItem: name => {
      data.delete(name);
    },
  };
}
