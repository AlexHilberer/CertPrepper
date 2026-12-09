import local from './local.js';

const modules = import.meta.glob(['./*.js', './*.jsx', '!./index.js'], { eager: true });

/** The edition chosen at build time by `VITE_EDITION` (default `local`): a module of this folder with the same name. */
function pick(name) {
  const found = Object.entries(modules).find(([path]) => path.replace(/^\.\/|\.jsx?$/g, '') === name);
  if (!found) throw new Error(`There is no edition called "${name}" in shared/edition.`);
  return found[1].default;
}

export const edition = import.meta.env.VITE_EDITION ? pick(import.meta.env.VITE_EDITION) : local;
