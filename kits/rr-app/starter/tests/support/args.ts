import { RouterContextProvider } from "react-router";

type Args<Params> = { request: Request; url: URL; pattern: string; params: Params; context: RouterContextProvider };

// What React Router passes a loader or action, for calling one straight from a test. A route
// with params (`notes.$id.tsx`) takes them as they'd be: `requestArgs("/notes/1", {}, { id: "1" })`.
export function requestArgs(path: string, init?: RequestInit): Args<Record<string, never>>;
export function requestArgs<const Params extends Record<string, string>>(path: string, init: RequestInit, params: Params): Args<Params>;
export function requestArgs(path: string, init: RequestInit = {}, params: Record<string, string> = {}): Args<Record<string, string>> {
  const url = new URL(path, "http://localhost");
  return { request: new Request(url, init), url, pattern: url.pathname, params, context: new RouterContextProvider() };
}

// A form posted to `path`, as a browser sends it.
export function formArgs(path: string, fields: Record<string, string>): Args<Record<string, never>>;
export function formArgs<const Params extends Record<string, string>>(path: string, fields: Record<string, string>, params: Params): Args<Params>;
export function formArgs(path: string, fields: Record<string, string>, params: Record<string, string> = {}): Args<Record<string, string>> {
  const body = new FormData();
  for (const [name, value] of Object.entries(fields)) body.append(name, value);
  return requestArgs(path, { method: "POST", body }, params);
}
