# Gmail sign-in file for the Claude Code route (one time, about 5 minutes)

The scanner reads Gmail through Google's own API with read-only access. Google asks each person to
make their own sign-in file, so no one else's app ever touches their mail. Give these steps one at
a time and wait for "done" after each. Never do them for the person.

If this feels like too much, the tracker alone or the Claude chat route with the Gmail connector
works without any of it.

1. Open console.cloud.google.com and sign in with the Gmail account to scan.
2. At the top, open the project picker, then New project. Any name works, for example "leak check".
   Create it and make sure it is the selected project.
3. Search the top bar for "Gmail API", open it and click Enable.
4. Open "Google Auth Platform" (older screens call it "OAuth consent screen") and click Get started.
   App name: anything. Support email: their own. Audience: External. Contact email: their own.
   Agree and create.
5. Under Audience, find Test users, click Add users and add every Gmail address they will scan.
   Leave the app in Testing.
6. Open Clients (older screens: Credentials, then Create credentials, then OAuth client ID).
   Application type: Desktop app. Any name. Create, then Download JSON.
7. Rename the downloaded file to `credentials.json` and move it into `~/.capykind-leak-check/`
   (on a Mac: Finder, Go, Go to Folder, type `~/.capykind-leak-check`). Run `leakcheck.py setup`
   first if the folder does not exist yet.
8. Run `python3 scripts/leakcheck.py refresh`. A browser window asks them to sign in. Google says
   the app is not verified, which is expected for their own test app: Advanced, then Go to
   (their app name), then allow read-only Gmail access.

The token Google returns is saved next to `credentials.json` in that folder and is only able to
read mail. To remove access later: myaccount.google.com, Security, Your connections to third-party
apps, then their app, then Delete all connections.
