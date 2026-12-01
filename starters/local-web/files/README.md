# __PROJECT_NAME_TEXT__

This is a dependency-free local web starter. Project setup is complete; the requested first feature is delivered and verified separately through the factory's scope, checks, independent QA and acceptance flow.

Run locally:

```sh
python3 app.py --port 8000
```

Open the local URL corresponding to the printed port. The server binds only to 127.0.0.1. Use Ctrl-C to stop it.

Run tests:

```sh
python3 -m unittest discover -s tests -v
```

The factory also runs a reviewed recipe snapshot from protected Git metadata to compile source, run tests and start/probe/stop the app. It is not selected from model output. No remote, commit or deployment is created by setup. Keep local user data under ignored `.local/` storage rather than in tracked fixtures.
