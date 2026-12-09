import { useState } from 'react';
import { useAuth } from '../../shared/session/auth.jsx';
import useAction from '../../shared/hooks/useAction.js';
import { edition } from '../../shared/edition/index.js';
import Icon from '../../shared/ui/Icon.jsx';

const { external } = edition;

function PasswordLogin() {
  const { login } = useAuth();
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const signIn = useAction();

  function handleSubmit(event) {
    event.preventDefault();
    return signIn.run(() => login(username, password));
  }

  return (
    <form className="login-form" onSubmit={handleSubmit}>
      <label>
        Username
        <input
          value={username}
          onChange={event => setUsername(event.target.value)}
          autoComplete="username"
          autoFocus
          required
        />
      </label>
      <label>
        Password
        <input
          type="password"
          value={password}
          onChange={event => setPassword(event.target.value)}
          autoComplete="current-password"
          required
        />
      </label>
      {signIn.error && (
        <p className="message-error" role="alert">
          {signIn.error.message}
        </p>
      )}
      <button type="submit" className="button button-primary" disabled={signIn.isBusy}>
        {signIn.isBusy ? 'Signing in…' : 'Sign in'}
      </button>
    </form>
  );
}

function AuthentikLogin() {
  return (
    <div className="login-form">
      <a className="button button-primary" href="/api/auth/oidc/login/">
        Sign in with Authentik
      </a>
    </div>
  );
}

export default function Login() {
  const { authMode, retry } = useAuth();

  if (authMode === null) {
    return (
      <section className="login">
        <h1>Can't reach the server</h1>
        <p className="login-hint">It may still be waking up. Try again in a moment.</p>
        <button type="button" className="button button-primary" onClick={retry}>
          <Icon name="refresh" />
          Try again
        </button>
      </section>
    );
  }

  return (
    <section className="login">
      <h1>Welcome back</h1>
      <p className="login-hint">Sign in to continue</p>
      {external && authMode === external.mode && <external.LoginView />}
      {authMode === 'local' && <PasswordLogin />}
      {authMode === 'authentik' && <AuthentikLogin />}
    </section>
  );
}
