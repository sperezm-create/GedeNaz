[app]
p4a.branch = develop
title = GedeNaz
package.name = gedenaz
package.domain = cl.gedenaz
source.dir = ..
source.include_exts = py,kv,pem,sql,png
source.exclude_dirs = .git,venv,.venv,.venv-mobile,mobile/venv,docs,tests,.buildozer,build
source.exclude_patterns = .env,env.tidb,secrets/*,*.sqlite3,*.sqlite3-wal,*.sqlite3-shm
version = 0.1.0
requirements = python3,kivy,mysql-connector-python,python-dotenv,tzdata
orientation = portrait
fullscreen = 0

android.permissions = INTERNET
android.api = 35
android.minapi = 24
android.archs = arm64-v8a
android.accept_sdk_license = True

[buildozer]
log_level = 2
warn_on_root = 1
