import { useState, type FormEvent } from "react";
import { Navigate, useLocation } from "react-router-dom";
import {
  ApiError,
  useMe,
  useRequestCode,
  useVerifyCode,
} from "../../api/hooks/useAuth";
import { Panel } from "../../components/Panel";
import { ThemeToggle } from "../../components/ThemeToggle";
import fr from "../../i18n/fr.json";

const ERRORS: Record<number, string> = {
  401: fr.login.errors.invalidCode,
  422: fr.login.errors.invalidPhone,
  429: fr.login.errors.tooManyCodes,
};

function errorMessage(error: Error) {
  const known = error instanceof ApiError ? ERRORS[error.status] : undefined;
  return known ?? fr.login.errors.unavailable;
}

export function Login() {
  const { data: me } = useMe();
  const from: string = useLocation().state?.from ?? "/";
  const requestCode = useRequestCode();
  const verifyCode = useVerifyCode();
  const [phone, setPhone] = useState("");
  const [code, setCode] = useState("");
  const codeSent = requestCode.isSuccess;
  const error = requestCode.error ?? verifyCode.error;

  if (me) return <Navigate to={from} replace />;

  function submit(event: FormEvent) {
    event.preventDefault();
    if (codeSent) verifyCode.mutate({ phone, code });
    else requestCode.mutate(phone);
  }

  function changePhone() {
    setCode("");
    requestCode.reset();
    verifyCode.reset();
  }

  return (
    <main className="login">
      <div className="brand">
        <span className="logo">{fr.app.logo}</span>
        {fr.app.title}
      </div>
      <Panel title={fr.login.title}>
        <form className="grid" onSubmit={submit}>
          {codeSent ? (
            <div key="code">
              <label htmlFor="code">{fr.login.code}</label>
              <input
                id="code"
                inputMode="numeric"
                autoComplete="one-time-code"
                pattern="[0-9]{6}"
                maxLength={6}
                required
                autoFocus
                value={code}
                onChange={(event) => setCode(event.target.value)}
              />
              <p className="note">{fr.login.codeHelp}</p>
            </div>
          ) : (
            <div key="phone">
              <label htmlFor="phone">{fr.login.phone}</label>
              <input
                id="phone"
                type="tel"
                autoComplete="tel"
                required
                value={phone}
                onChange={(event) => setPhone(event.target.value)}
              />
              <p className="note">{fr.login.phoneHelp}</p>
            </div>
          )}
          {error && (
            <p className="error" role="alert">
              {errorMessage(error)}
            </p>
          )}
          <button
            type="submit"
            className="pri"
            disabled={requestCode.isPending || verifyCode.isPending}
          >
            {codeSent ? fr.login.submit : fr.login.requestCode}
          </button>
          {codeSent && (
            <button type="button" onClick={changePhone}>
              {fr.login.changePhone}
            </button>
          )}
        </form>
      </Panel>
      <ThemeToggle />
    </main>
  );
}
