# Install, check, update and remove the toolkit

The setup uses a Python you already have and works in the toolkit's folder. It changes no system software. It ends with a result on sample data, so you can see that it works before you connect anything.

## Install it

You need Python 3.10 or later. With Git, get this release:

```
git clone --branch v1.5.1 https://github.com/heliacon/web-data-toolkit.git
cd web-data-toolkit
```

Git then says that you are in a "detached HEAD" state. That's normal when you clone one release, and you can ignore it.

Without Git, download the [ZIP file of this release](https://github.com/heliacon/web-data-toolkit/archive/refs/tags/v1.5.1.zip), extract it and open a terminal in the new folder.

Then run the setup:

| System | Command |
|---|---|
| macOS or Linux | `./setup.sh` |
| Windows | `.\setup.ps1` in Windows PowerShell 5.1 or PowerShell 7 |

If Windows doesn't let you run scripts, this allows it for one run only:

```
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

The setup does this, in this order:

1. It finds a Python 3.10 or later and shows its path and version. It looks at `python3` first and then at `python3.15` down to `python3.10`. On Windows it asks `py -3` first.
2. It makes an environment in `.venv` and installs the packages there.
3. It imports every package in `requirements.txt` and runs `pip check`.
4. It makes the sample data, diagnoses a drop in clicks and runs one SQL report.

It asks no questions. You can run it again at any time. It repairs what's damaged and keeps the rest.

### Use another Python

Give its path. If `.venv` has another version, the setup renames that folder and makes a new one:

```
./setup.sh --python /path/to/python3        # Windows: .\setup.ps1 -Python C:\path\to\python.exe
```

### If you have no Python

Install one from [python.org](https://www.python.org/downloads/) and run the setup again. Or let the setup call your package manager:

```
./setup.sh --system-packages                # Windows: .\setup.ps1 -SystemPackages
```

That's the only option that changes system software. It does nothing when you already have a Python that works. `--yes` has no effect now.

### Without the setup script

These are the same steps by hand on macOS and Linux:

```
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
python -m toolkit.demo
```

On Windows the first two are `py -3 -m venv .venv` and `.\.venv\Scripts\Activate.ps1`.

## Check it

Activate the environment (`source .venv/bin/activate`, on Windows `.\.venv\Scripts\Activate.ps1`) and run:

```
python -m toolkit.doctor
```

It looks at Python, the environment, the packages, your configuration, the database, the reports, the dashboard and whether a credential file is there. It changes nothing and doesn't connect to Google. Each problem has a code and one step that repairs it. The exit status is 1 when there's a problem.

If you ask somebody for help, you can send them what it prints. It never opens a credential file, and it leaves out your property and the name of your home folder. Read it once before you send it anyway. Don't send your database, `toolkit/config.json` or anything in `GSC-setup/`.

## Repair it

```
python -m toolkit.repair              # what it would change
python -m toolkit.repair --write      # change it
```

This only repairs the environment in `.venv`. If Python in there doesn't start, run the setup again, which does the same repair.

## Update it

1. Copy your configuration and the settings in the pull scripts to `backups/`. In v1.5.0 and earlier this command isn't there, so copy `toolkit/config.json` yourself:

   ```
   python -m toolkit.update --backup
   ```

2. Get the new release. If you changed a pull script, Git stops and names it. Run `git stash` before and `git stash pop` after:

   ```
   git fetch --tags
   git checkout <the new version, such as v1.5.1>
   ```

   With a ZIP file, extract the new release into a new folder. Then copy `toolkit/config.json`, `GSC-setup/gsc.db` and your credential file to the same places in it, and run the setup there.

3. See what the update would change, then do it:

   ```
   python -m toolkit.update
   python -m toolkit.update --write
   ```

It checks the schema version of your database before it changes anything and stops if a newer release made that database. Then it copies the configuration, updates the packages and migrates the database if it has to, with a copy of the database made first.

## Remove it

First stop the dashboard and any scheduled job that uses the toolkit. Then remove the software:

```
rm -rf .venv .venv.old-*              # Windows: Remove-Item -Recurse -Force .venv, .venv.old-*
```

Your data is still there after that. To remove it too is a separate step and you can't undo it. Keep a copy of `GSC-setup/gsc.db` if you might want the history, because Google only keeps about 16 months.

| What | Where |
|---|---|
| Your Search Console data | `GSC-setup/gsc.db` |
| Your credentials and sign-in | `GSC-setup/client_secret.json`, `GSC-setup/service_account.json`, `GSC-setup/token.json` |
| Your configuration and copies of it | `toolkit/config.json`, `backups/` |
| Results with your pages and searches in them | `runs/` |
| Sample data | `demo/` |

pip also keeps a copy of downloaded packages for all your projects. `python3 -m pip cache purge` clears it.

When you have what you want to keep, delete the toolkit's folder. If you signed in with OAuth, also remove the access in your [Google account](https://myaccount.google.com/connections). Delete a service account or its key in Google Cloud.

## Error codes

The codes stay the same from one release to the next.

| Code | What it means | What to do |
|---|---|---|
| WDT101 | There's no Python 3.10 or later, or the one you named doesn't work | Install one, or name one with `--python` |
| WDT102 | Python is there but can't make an environment. On Debian and Ubuntu that's a package of its own | Install the package that the message names, such as `python3.11-venv`, and run the setup again |
| WDT103 | `--system-packages` couldn't install Python | Read what the package manager said, or install Python yourself |
| WDT104 | There's no environment in `.venv` | Run the setup |
| WDT105 | The environment isn't complete, or its Python doesn't start | Run the setup. Your files in `.venv` are kept |
| WDT106 | The environment has an older Python than 3.10 | Run the setup. It renames the old environment and makes a new one |
| WDT107 | A package is missing, too old or doesn't import | Run the setup |
| WDT108 | `pip check` found two packages that don't fit together | Run the command in the message |
| WDT109 | pip couldn't install the packages | Check your internet connection or proxy and run the setup again |
| WDT110 | The sample data didn't give the answer it should | Download the release again into a new folder |
| WDT201 | The configuration can't be used | Correct the entry in the message |
| WDT202 | The database in the configuration isn't there | Run a pull, or correct `sqlite_db` |
| WDT203 | The database can't be read | Close the programs that use it, or put back a copy |
| WDT204 | The database hasn't got the tables or columns that the reports read | Correct `sqlite_db`, or pull into a new database |
| WDT205 | A newer release made this database | Use that release or a later one |
| WDT206 | The database couldn't be migrated. It's as it was | Keep the copy in `backups/` and [report it](https://github.com/heliacon/web-data-toolkit/issues) |
| WDT301 | SQL files are missing | Download the release again and put them back |
| WDT302 | The dashboard can't be made from the sample data | Download the release again and put the files back |
| WDT401 | A credential file is empty | Download it from Google Cloud again |
