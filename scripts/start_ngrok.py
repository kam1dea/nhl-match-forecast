"""Start an authenticated ngrok tunnel to the locally running Flask app."""
import getpass
import os
import socket
import sys
import threading


def open_tunnel(username, password):
    if not os.environ.get("NGROK_AUTHTOKEN"):
        raise ValueError("Установите переменную окружения NGROK_AUTHTOKEN.")
    if not username or ":" in username or any(c in username for c in "\r\n"):
        raise ValueError("Укажите непустой логин без двоеточия и перевода строки.")
    if len(password) < 12 or any(c in password for c in "\r\n"):
        raise ValueError("Пароль должен содержать не менее 12 символов.")
    try:
        with socket.create_connection(("127.0.0.1", 5000), timeout=2):
            pass
    except OSError:
        raise ValueError("Сначала запустите приложение: python app.py") from None
    try:
        import ngrok
    except ImportError:
        raise ValueError("Установите зависимости: python -m pip install -r requirements-ngrok.txt") from None
    return ngrok.forward("127.0.0.1:5000", authtoken_from_env=True,
                         basic_auth=[f"{username}:{password}"])


def main():
    if not os.environ.get("NGROK_AUTHTOKEN"):
        print("Установите NGROK_AUTHTOKEN в этом терминале; не отправляйте токен в чат.", file=sys.stderr)
        return 1
    try:
        username = input("Логин для доступа к демонстрации: ").strip()
        password = getpass.getpass("Пароль для доступа (минимум 12 символов): ")
        listener = open_tunnel(username, password)
    except (ValueError, EOFError, KeyboardInterrupt) as exc:
        print(f"\nЗапуск отменён: {exc}", file=sys.stderr)
        return 1
    except Exception:
        print("Не удалось открыть ngrok. Проверьте токен, подключение и настройки аккаунта.", file=sys.stderr)
        return 1
    url = listener.url()
    print(f"\nЗащищённая ссылка: {url}")
    print("Остановить доступ: Ctrl+C. Посетители с паролем могут изменять данные проекта.")
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        print("\nТуннель закрывается.")
    finally:
        import ngrok
        ngrok.disconnect(url)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
