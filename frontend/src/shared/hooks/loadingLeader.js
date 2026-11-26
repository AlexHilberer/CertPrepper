/** Which of the spinners on screen is shown: the one that started first, so a page never shows several at once. */
export function createLeader() {
  let order = [];
  const listeners = new Set();
  const notify = () => listeners.forEach(listener => listener());
  return {
    join(id) {
      if (order.includes(id)) return;
      order = [...order, id];
      notify();
    },
    leave(id) {
      if (!order.includes(id)) return;
      order = order.filter(item => item !== id);
      notify();
    },
    leader: () => order[0],
    subscribe(listener) {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
  };
}

export const spinners = createLeader();
