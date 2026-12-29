# Builder Badge Coach

[Español](README.md)

An email coach that helps the students of an **AWS Student Builder Group** reach the 21 AWS Builder Center badges. Under the
[Student Rewards](https://builder.aws.com/student-rewards) rules of December 2026, verified students get $10 in AWS credits at 7
badges, $20 at 14, and a $100 voucher for AWS Certified Cloud Practitioner at 21. AWS can change those rules.

Each student gets an email at the hour they choose: what to do today, how far the next reward is, and **what time their streak day
closes on their own clock** (AWS counts days in UTC). The group leader gets a dashboard with everyone's progress.

Every leader installs it in their own AWS account. With daily emails it costs an estimated **$0.69 a month for 100 students** and
about $4 to $6 for 1,000 ([breakdown, in Spanish](docs/COSTOS.md)).

This is a community project. It is not an AWS product and is not affiliated with AWS.

## Try it without an AWS account

```bash
pip install -r src/requirements.txt boto3 "moto[dynamodb,ssm]"
python scripts/local.py --demo   # then open http://localhost:8787/_dev
```

The demo group is fictional and nothing leaves your computer.

## Install it for your group

You need Python 3.12+, AWS CLI v2, the SAM CLI, an AWS account, and a domain (or a university subdomain) to send from.

The emails, student page and dashboard are available in English, Spanish and Portuguese. The installer and most docs are in Spanish.
If you don't read Spanish, open this folder with an agent (Claude Code, Kiro, Amazon Q Developer): it reads
[`AGENTS.md`](AGENTS.md), asks you the questions in your language, shows you the cost and deploys.

By hand:

```bash
python scripts/bbb.py doctor        # tools, credentials, SES sandbox status
python scripts/bbb.py init          # questions about your group -> group.config.json
python scripts/bbb.py costs -n 100  # monthly estimate
python scripts/bbb.py deploy        # prints the sign-up URL and your dashboard URL
python scripts/bbb.py identity      # DNS records so your emails stay out of spam
python scripts/bbb.py ses-request   # text to request SES production access
```

Request SES production access before you announce it. A new account can only send 200 emails a day, to verified addresses.

## What is stored

Email, Builder Center alias, public badges, preferences and check-ins, all in the leader's AWS account. There are no analytics or
tracking pixels. Students can pause, unsubscribe or delete everything. Details: [privacy, in Spanish](docs/PRIVACIDAD.md) and
[Chrome extension privacy](docs/EXTENSION-PRIVACIDAD.md) (English below the Spanish text).

## License

[MIT](LICENSE)
