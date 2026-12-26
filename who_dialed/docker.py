import subprocess
import tempfile

from .packets import clean


def docker(*args, timeout=900, check=True):
    with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as errors:
        try:
            done = subprocess.run(
                ["docker", *args], stdout=output, stderr=output if args[0] == "logs" else errors,
                stdin=subprocess.DEVNULL, timeout=timeout, check=False,
            )
        except FileNotFoundError as exc:
            raise RuntimeError("Docker was not found. Install Docker and make sure it is on PATH.") from exc
        except PermissionError as exc:
            raise RuntimeError("No permission to run Docker. Check your Docker installation.") from exc
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(f"Docker {args[0]} timed out. Check the Docker daemon.") from exc
        if done.returncode:
            if not check:
                return ""
            errors.seek(max(0, errors.tell() - 2048))
            message = (done.stderr or errors.read()).decode("utf-8", "replace").strip()
            if "permission denied" in message.lower() or "access is denied" in message.lower():
                raise RuntimeError("No permission for the Docker socket. Check Docker access for your account.")
            if any(s in message.lower() for s in ("cannot connect", "is the docker daemon", "error during connect")):
                raise RuntimeError("Docker is not running. Start Docker and try again.")
            raise RuntimeError(f"docker {args[0]} failed: {clean(message[-400:])}")
        limit = 32 * 1024 * 1024 if "tshark" in args else 1024 * 1024
        if output.tell() > limit:
            raise RuntimeError(f"Docker {args[0]} output is too large. Try a shorter recording.")
        output.seek(0)
        return output.read(limit).decode("utf-8", "replace").rstrip("\r\n")
