# Translation service on Staging

[`deploy/staging.sh`](../deploy/staging.sh) runs the service in the separate rootless Docker of the
GamerHQ Staging bot. Production, the firewall and SELinux are not changed, and no port is published.

Only with the owner's approval, as root on the server. `COMMIT` is the reviewed commit of this repository:

```bash
curl -fsSL https://raw.githubusercontent.com/Duy-Phan96/gamerhq-skill-translator/COMMIT/deploy/staging.sh -o /root/translator-staging.sh
bash /root/translator-staging.sh install COMMIT
```

It ends with `TRANSLATOR_READY`. The first build downloads about 2.5 GB and needs 12 GB of free disk space.
The Staging bot finds the service by its name, `http://gamerhq-translator:8080`.

| Command | What it does |
| --- | --- |
| `status` | State, memory and the last log lines. Texts are never logged |
| `stop` / `start` | The service does not start by itself, so it needs no memory between two tests |
| `remove` | Deletes container and images |
