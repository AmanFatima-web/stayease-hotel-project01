# StayEase Hotel & Suites

**Project 01: Secure Full-Stack Web Application. Deployment, Network Analysis and Troubleshooting**
Data Communication and Computer Networks Lab, ITU | Instructor: Mr Zeeshan Ali

StayEase is a three-tier hotel booking app. Guests register, log in and book rooms; admins can view all users. The app was deployed twice (two VMs, then Docker), then secured and analysed at the network level.

## Team

| Partner | Roll no. | Contribution |
|---|---|---|
| Zara Chaudhary | bscs25075 | React frontend, VM1 (Nginx, TLS, rate limit, UFW), Docker deployment, test evidence |
| Aman Fatima | bscs25087 | Flask backend (JWT, roles, bcrypt, AES-256-GCM), database, VM2 (API + MySQL), `test_api.sh` |

## Tech stack

React (Vite) | Flask + gunicorn | MySQL | Nginx | UFW | Docker Compose

## Architecture

```
Client --HTTPS :443--> VM1 web  192.168.75.10   Nginx, TLS, login rate limit
                          |
                          | HTTP :8000 (api.lab.local)
                          v
                       VM2 api  192.168.75.20   Flask API + MySQL (127.0.0.1 only)
```

Lab subnet: `192.168.75.0/24`. The same app also runs in Docker on `192.168.75.30`, on the bridge network `lab-net`, with only port 443 published.

## Security highlights

- JWT in a `Secure; HttpOnly; SameSite` cookie, with `user` and `admin` roles
- bcrypt password hashing and AES-256-GCM encryption of sensitive data
- HTTPS only (TLS 1.2 and 1.3), HTTP redirected with 301
- Login rate limit in Nginx (429 after repeated attempts)
- UFW default deny, database never exposed to the network
- No secrets in the code; all keys come from environment variables

## Project parts

| Part | Topic |
|---|---|
| 1 | Application development (frontend, REST API, auth, encryption) |
| 2 | Addressing plan, name resolution, VM deployment |
| 3 | HTTPS and TLS verification |
| 4 | Firewall configuration and nmap tests |
| 5 | Docker deployment and VM vs container comparison |
| 6 | Break and fix (six faults, three per partner) |


```

No secrets, private keys or `node_modules` are in this repository.
