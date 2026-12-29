# Translation service on the server

[`deploy/translator.sh`](../deploy/translator.sh) runs the service next to a GamerHQ bot. The firewall
and SELinux are not changed, no port is published, and the bot is not restarted.

| | `staging` | `production` |
| --- | --- | --- |
| Docker | Separate rootless Docker of Staging | Normal Docker of the server |
| Network | `gamerhq-staging-private` | `app_default`, the network of the bot |
| After a reboot | Stays off, start it for a test | Starts by itself |

Only with the owner's approval, as root on the server. `COMMIT` is the reviewed commit of this
repository, `AREA` is `staging` or `production`:

```bash
curl -fsSL https://raw.githubusercontent.com/Duy-Phan96/gamerhq-skill-translator/COMMIT/deploy/translator.sh -o /root/translator.sh
bash /root/translator.sh AREA install COMMIT
```

It ends with `TRANSLATOR_READY`. The first build downloads about 2.5 GB and needs 12 GB of free disk space.
The bot finds the service by its name, `http://gamerhq-translator:8080`. The service may use at most
768 MB memory and 2 processor cores.

| Command | What it does |
| --- | --- |
| `bash /root/translator.sh AREA status` | State, memory and the last log lines. Texts are never logged |
| `bash /root/translator.sh AREA stop` / `start` | While it is stopped, `/say` and **Translate** answer that the translator is not available |
| `bash /root/translator.sh AREA remove` | Deletes container and images |
