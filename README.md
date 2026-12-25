# CR Clan Manager

- Utilize Clash Royale API to manage Google Sheets

## Setup APIs

Secrets are saved in the macOS Keychain, not in files. Run the commands below in the [virtual environment](#setup-virtual-environment). `python main.py secret status` shows what is saved.

### Google service account

1. Create a project in the [Google Cloud console](https://console.cloud.google.com/)
2. Enable `Google Drive API` and `Google Sheets API`
3. Create a service account. It needs no role
4. Add a JSON key to the service account and download it
5. Save the key, then delete the downloaded file

   ```sh
   python main.py secret set google-key <json file>
   ```

6. Share the Google Sheet with the account that the command prints, as an editor

### [Clash Royale API](https://developer.clashroyale.com/#/)

- Generate key and fill `token` into `config/crapi.json`

---

## Run

### Using Makefile

```sh
make run
```

### Using command (will activate venv)

#### Setup Virtual Environment

```sh
source venv_setup.sh
```

#### Execute

Interactive REPL:

```sh
python main.py
```

One-shot subcommands:

```sh
python main.py show members
python main.py update donation 5/1
```

#### Exit Virtual Environment

```sh
deactivate
```
