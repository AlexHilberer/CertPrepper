const holders = new WeakMap();

/** Marks `root` as a focus zone and returns the function that leaves it; the mark stays until every holder left. */
export function enterFocusZone(root) {
  holders.set(root, (holders.get(root) ?? 0) + 1);
  root.dataset.zone = 'focus';
  let isLeft = false;
  return () => {
    if (isLeft) return;
    isLeft = true;
    const left = holders.get(root) - 1;
    holders.set(root, left);
    if (left === 0) delete root.dataset.zone;
  };
}
