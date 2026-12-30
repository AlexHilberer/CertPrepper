import { useEffect } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { useAuth } from '../shared/session/auth.jsx';
import useAction from '../shared/hooks/useAction.js';
import usePopover from '../shared/hooks/usePopover.js';
import ErrorNote from '../shared/ui/ErrorNote.jsx';

function initials(username) {
  return (
    username
      .split(/[\s._-]+/)
      .filter(Boolean)
      .slice(0, 2)
      .map(part => part[0].toUpperCase())
      .join('') || '?'
  );
}

function moveFocus(event, container) {
  if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return;
  event.preventDefault();
  const items = [...container.querySelectorAll('[role="menuitem"]')];
  const index = items.indexOf(document.activeElement);
  items[(index + (event.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length]?.focus();
}

export default function UserMenu() {
  const { user, logout } = useAuth();
  const { isOpen, toggle, close, container } = usePopover({ onKeyDown: moveFocus });
  const signOut = useAction(logout);
  const location = useLocation();

  useEffect(close, [location.pathname]);

  useEffect(() => {
    if (isOpen) container.current.querySelector('[role="menuitem"]')?.focus();
  }, [isOpen]);

  return (
    <div className="user-menu" ref={container}>
      {isOpen && (
        <div className="user-menu-panel" role="menu" aria-label="Account">
          <div className="user-menu-identity">
            <strong>{user.display_name}</strong>
            {user.display_name !== user.username && <span>{user.username}</span>}
            <span>{user.role}</span>
          </div>
          <Link to="/settings" role="menuitem" className="user-menu-item">
            Settings
          </Link>
          {user.is_admin && (
            <Link to="/admin" role="menuitem" className="user-menu-item">
              Admin
            </Link>
          )}
          <button
            type="button"
            role="menuitem"
            className="user-menu-item is-danger"
            onClick={signOut.run}
            disabled={signOut.isBusy}
          >
            Log out
          </button>
          <ErrorNote error={signOut.error} />
        </div>
      )}
      <button type="button" className="user-button" onClick={toggle} aria-expanded={isOpen} aria-haspopup="menu">
        <span className="avatar-initials" aria-hidden="true">
          {initials(user.display_name)}
        </span>
        <span className="user-button-text">
          <span className="user-button-name">{user.display_name}</span>
          <span className="user-button-role">{user.role}</span>
        </span>
      </button>
    </div>
  );
}
