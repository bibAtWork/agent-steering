#!/usr/bin/env bash
# SessionStart hook: records HEAD once per session, so the Stop hook can tell what the session changed.
# Keyed by session_id and never overwritten: resuming or compacting keeps the base, parallel sessions
# keep their own.
cd "$(dirname "$0")/../.." || exit 0
# Claude Code runs $CLAUDE_ENV_FILE before every shell command, inside the sandbox. The sandbox routes the
# network through a proxy given in HTTPS_PROXY, which the JVM (Gradle, Maven) ignores: pass it on as Java
# system properties. Without a proxy (sandbox off, Kiro) this does nothing.
if [ -n "${CLAUDE_ENV_FILE:-}" ]; then
  cat >>"$CLAUDE_ENV_FILE" <<'ENV'
_agent_proxy=${HTTPS_PROXY:-${https_proxy:-}}
if [ -n "$_agent_proxy" ]; then
  _agent_proxy=${_agent_proxy#*://}; _agent_proxy=${_agent_proxy%%/*}; _agent_proxy=${_agent_proxy##*@}
  case "${JAVA_TOOL_OPTIONS:-}" in *-Dhttps.proxyHost=*) ;; *)
    export JAVA_TOOL_OPTIONS="${JAVA_TOOL_OPTIONS:+$JAVA_TOOL_OPTIONS }-Dhttps.proxyHost=${_agent_proxy%:*} -Dhttps.proxyPort=${_agent_proxy##*:} -Dhttp.proxyHost=${_agent_proxy%:*} -Dhttp.proxyPort=${_agent_proxy##*:} -Dhttp.nonProxyHosts=localhost|127.0.0.1" ;;
  esac
fi
unset _agent_proxy
ENV
fi
id=$(python3 scripts/agent-hooks/hook_input.py session 2>/dev/null)
dir=$(git rev-parse --git-path agent-sessions 2>/dev/null) || exit 0
mkdir -p "$dir" || exit 0
find "$dir" -type f -mtime +30 -delete 2>/dev/null
marker="$dir/${id:-default}"
[ -s "$marker" ] && exit 0
git rev-parse HEAD >"$marker" 2>/dev/null || rm -f "$marker"
exit 0
