# Credentials

Use OAuth to sign in as yourself or a service account if the pull has to run without you. If you already have the BigQuery export, go to
[step 5](#5-read-an-existing-export-from-your-own-machine) to run reports on it, or to [step 3](#3-service-account-no-browser) to copy it into a local database.

## Which credential for which path

| Path | Credential | File in `GSC-setup/` | Search Console access |
|---|---|---|---|
| API, signing in as yourself | OAuth client | `client_secret.json`, then `token.json` after the first sign-in | Your own account, as a user of the property |
| API, without a browser | Service account | `service_account.json` | The service account added as a user of the property |
| BigQuery to local | Service account | `service_account.json` | None, since it reads the export |
| BigQuery only, with the toolkit | Your own Google Cloud sign-in through the `bq` command line | None | None, since it reads the export |

OAuth is less work for one site because you don't have to add anyone to the property. Set `AUTH_METHOD` at the top of `basic_gsc_pull.py` to `"oauth"` or `"service_account"` (the
default). Both only ask for read access, `webmasters.readonly`.

## 1. A Google Cloud project with the Search Console API

You need this for the API pull and the index check. The BigQuery export doesn't use it, so go to [step 4](#4-create-the-bulk-export-to-bigquery) to create an export. If you already have one, go to
[step 5](#5-read-an-existing-export-from-your-own-machine) to run reports on it or [step 3](#3-service-account-no-browser) to copy it into a local database.

1. Open the [Google Cloud console](https://console.cloud.google.com/) and create a project, or pick one you have.
2. Search for "Search Console" in **APIs & Services > Library** and enable the Search Console API. Its service name is
   `searchconsole.googleapis.com`.

Source: [Search Console API prerequisites](https://developers.google.com/webmaster-tools/v1/prereqs).

## 2. OAuth: sign in as yourself

### Only you will use it

Google has a **Personal** type for this. It has no test users and you don't have to sign in again every week. It hasn't been
tested with the toolkit yet, so if it gives you trouble use the other way below.

1. Open the [Personal mode page](https://console.cloud.google.com/auth/overview/personal) with the Google account that can see
   your property. No other account will be able to sign in.
2. Pick or create the project. If it's a new one, go back to step 1 of this page and enable the Search Console API in it.
3. Choose **Desktop app** as the application type and create the client.
4. Download its JSON file straight away, because Google won't show you the secret again. Save it as
   `GSC-setup/client_secret.json`. Keep the file private, because anyone who has it can read your data. Git ignores it.
5. Set `AUTH_METHOD = "oauth"` in `GSC-setup/basic_gsc_pull.py`.

You can't change a project to or from Personal later.

### Other people will use it too

Set up the consent screen first, which Google now calls **Google Auth platform**.

1. Go to **Menu > Google Auth platform > Branding**. Click **Get Started** if it is not set up yet.
2. Under **App Information**, enter an **App name** and a **User support email**. Click **Next**.
3. Under **Audience**, select **External**, or **Internal** if you use Google Workspace and the property belongs to
   your organisation. Click **Next**.
4. Under **Contact Information**, enter an **Email address**. Click **Next**.
5. Under **Finish**, agree to the Google API Services User Data Policy. Click **Continue**, then **Create**.
6. For **External**: click **Audience**. Under **Test users**, click **Add users**, enter the Google account that
   can see your Search Console property and click **Save**.

Then make the client:

1. Go to **Menu > Google Auth platform > Clients** and click **Create Client**.
2. Click **Application type > Desktop app**, give it a name and click **Create**.
3. Download the client's JSON file straight away, because Google won't show you the secret again. Save it as
   `GSC-setup/client_secret.json`. Keep the file private, because anyone who has it can read your data. Git ignores it.
4. Set `AUTH_METHOD = "oauth"` in `GSC-setup/basic_gsc_pull.py`.

The first pull opens your browser. Sign in with the account you set up, which also needs access to the property in
Search Console. It then saves `GSC-setup/token.json` so you don't have to do it every time. Keep that one private too.

While an External app is in **Testing** though, Google expires the sign-in after 7 days so you might have to do it every week. If
a pull fails with a refresh error, delete `GSC-setup/token.json` and run it again.

Sources: [Configure the OAuth consent screen](https://developers.google.com/workspace/guides/configure-oauth-consent),
[Create credentials](https://developers.google.com/workspace/guides/create-credentials),
[Quick setup for personal use](https://support.google.com/cloud/answer/15544987#personal-mode-onboarding),
[Manage app audience](https://support.google.com/cloud/answer/15549945),
[Refresh token expiration](https://developers.google.com/identity/protocols/oauth2#expiration).

## 3. Service account: no browser

Make the account and its key first:

1. Go to **Menu > IAM & Admin > Service Accounts** and select the project.
2. Click **Create service account**, enter a name and click **Done**. Note the service account's email address.
3. Click the service account's email address, then the **Keys** tab.
4. Click **Add key > Create new key**, select **JSON** and click **Create**.
5. Save the file as `GSC-setup/service_account.json`. You can't download it again. Keep the file private, because anyone who has it can read your data. Git ignores it.

For the **API path**, add the service account to your property:

1. In Search Console, open the property and go to **Settings > Users and permissions**. You need to be an owner to see this.
2. Click **Add user** and enter the service account's email address.
3. Choose **Restricted user**. It can view the data, which is all the pull needs. If the index check is refused then try
   **Full user**, because Google only gives Restricted users part of URL Inspection.

Google's help page on users doesn't mention service accounts. If Search Console won't take the address then use OAuth.

For the **BigQuery to local path**, give it these two roles in **IAM & Admin** and nothing else:

| Role | Where | What it allows |
|---|---|---|
| BigQuery Data Viewer (`roles/bigquery.dataViewer`) | The export dataset | Read the tables |
| BigQuery Job User (`roles/bigquery.jobUser`) | The project | Run queries. You can't grant this one on a dataset |

Sources: [Create credentials](https://developers.google.com/workspace/guides/create-credentials),
[Managing owners, users and permissions](https://support.google.com/webmasters/answer/7687615),
[BigQuery access control](https://cloud.google.com/bigquery/docs/access-control).

## 4. Create the bulk export to BigQuery

You only need this for the BigQuery paths. A property owner has to set it up and the project needs billing turned on, since
BigQuery charges for storage and queries once you're past the free tier.

In the Google Cloud console:

1. Switch to the project you want the export in, or create one.
2. In **APIs & Services > Enabled APIs & Services**, make sure **BigQuery API** and **BigQuery Storage API** are
   enabled.
3. In BigQuery, create a dataset called `searchconsole` and choose its location. It's hard to move later. If you export more
   than one property then each needs its own dataset, with a name like `searchconsole_secondary`.
4. Go to **IAM and Admin** and click **Grant access**. Under **New principals**, enter
   `search-console-data-export@system.gserviceaccount.com`.
5. Give it **BigQuery Job User** on the project and **BigQuery Data Editor** on the project or just the dataset. Click **Save**.

In Search Console:

1. Go to **Settings > Bulk data export**.
2. Enter the **Cloud project ID**. That's the ID and not the project number.
3. Enter the name and location of the dataset you made. Both have to match exactly. Click **Continue**.

The first export can take up to 48 hours and only covers data from then on. If you want the history too, get it with the API pull.

Source: [Start a new bulk data export](https://support.google.com/webmasters/answer/12917675).

## 5. Read an existing export from your own machine

With `"engine": "bigquery"` in the config, the toolkit uses the `bq` command line, signed in as you.

1. Install the [Google Cloud CLI](https://cloud.google.com/sdk/docs/install). It includes `bq`.
2. Run `gcloud init`. It opens your browser to sign in and lets you pick the project.
3. Your account needs BigQuery Data Viewer on the export dataset and BigQuery Job User on the project.

Every query gets a dry run first and it stops if one would read more than `cost_limit_gb`, which is 20GB unless you change it.
Use `ask <playbook> --estimate` to see how much a whole playbook would read.
