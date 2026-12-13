# Part 3 · PostgreSQL on a free-tier VM

> ⏱ ≈ 12 min · [← back to the README](../README.md)

A Cloud Run instance loses its files when it stops, so the database cannot live there. It runs on a small
**Compute Engine VM**, which keeps its disk. The VM has **no public IP**: only Cloud Run reaches it, through the VPC
network, and every check below must say yes:

```mermaid
flowchart LR
  run["Cloud Run<br/>agent-api"] -- "Direct VPC egress<br/>TLS" --> fw["Firewall<br/>tcp:5432 from 10.128.0.0/20"]
  fw --> hba["pg_hba.conf<br/>subnet + TLS + password"] --> pg[("PostgreSQL<br/>agent-pg-vm")]
  net["Internet"] -. "no external IP: no route" .-x pg
```

---

## 3.1 Create the VM

Compute Engine → **VM instances** → **Create instance**.

**Machine configuration**

![machine](images/B01_vm_create_machine.png)

1. Name: `agent-pg-vm`
2. Region **us-central1**, zone **us-central1-a**
3. Series **E2**, machine type **e2-micro**
4. **Monthly estimate**: $7.11 with the default disk. It stays at $6.11 for the e2-micro even after the change
   below: the estimate uses list prices; the free tier is subtracted on the bill.

**OS and storage** → **Change**

![boot disk](images/B02_vm_create_bootdisk.png)

1. Operating system **Debian**, version **Debian GNU/Linux 13**
2. Boot disk type **Standard persistent disk** (the default *Balanced* is not free)
3. Size **30** GB

> [!TIP]
> 10 GB, the smallest size the image allows, is enough for this database. 30 GB is the free-tier maximum and leaves
> room for other small services on the VM ([Going further](05_production.md#other-services-on-the-vm)).

**Data protection** → **No backups**. The Console proposes a daily snapshot schedule by default; snapshots are billed
(backups for real data: [Going further](05_production.md)).

**Networking**

![networking](images/B03_vm_create_networking.png)

1. Network tags: `postgres` (the firewall rule in 3.2 targets this tag)
2. External IPv4 address: keep **Ephemeral** for now: the VM downloads PostgreSQL once. You remove it in 3.3.

**Observability** → untick **Install Ops Agent** (not needed for this lab, and the agent sends its data
with the VM's service account, which this VM does not have).

**Security** → Identity and API access → Service account: **No service account** (the database calls no Google API).

**Advanced** → **Automation** → Startup script

![startup script](images/B04_vm_create_startup_script.png)

1. Paste [`deploy/postgres-vm-startup.sh`](../deploy/postgres-vm-startup.sh). It installs PostgreSQL, makes it listen
   on the internal IP, and accepts user `agent` only from `10.128.0.0/20`, only over **TLS** (`hostssl`), with a
   password. Paste the whole file from the repository.

> [!TIP]
> Before **Create**, click **Equivalent code**: the Console shows the gcloud command for the form. It is the fastest
> way to learn the CLI.
>
> ![equivalent code](images/B04b_vm_equivalent_code.png)

Click **Create**. The startup script takes about 2 minutes.

---

## 3.2 Firewall: two rules, nothing else

A VPC network **blocks every incoming connection** unless a rule allows it. The `default` network comes with four
wide rules (`default-allow-ssh` and `default-allow-rdp` from the whole internet, `default-allow-icmp`,
`default-allow-internal` for every port inside the network). Replace them with the two this lab needs.

Search **firewall** in the Console → *VPC firewall rules* → **Create firewall rule**, twice:

| Field | Rule 1 | Rule 2 |
|---|---|---|
| Name | `allow-postgres-from-subnet` | `allow-ssh-from-iap` |
| Network · Direction | `default` · **Ingress** | `default` · **Ingress** |
| Targets | **Specified target tags** → `postgres` | **Specified target tags** → `postgres` |
| Source IPv4 ranges | `10.128.0.0/20` (Cloud Run's traffic) | `35.235.240.0/20` (Identity-Aware Proxy) |
| Protocols and ports | **TCP** `5432` | **TCP** `22` |

Then tick `default-allow-ssh`, `default-allow-rdp`, `default-allow-icmp`, `default-allow-internal` → **Delete**.
The list keeps only your two rules:

![firewall](images/B07_firewall_rules.png)

1. `allow-postgres-from-subnet`: Postgres, from the Cloud Run subnet only.
2. `allow-ssh-from-iap`: SSH, from Identity-Aware Proxy only.

> [!NOTE]
> The **SSH** button of the Console still works: it goes through Identity-Aware Proxy, whose address range is
> `35.235.240.0/20` ([IAP TCP forwarding](https://docs.cloud.google.com/iap/docs/using-tcp-forwarding)).
> Delete the default rules only in a project used for this course: other VMs may rely on them.

---

## 3.3 Remove the external IP

The external IP was only for the download. Wait until the startup script has finished: VM instances → `agent-pg-vm`
→ **Logs** → *Serial port 1 (console)* shows `Finished google-startup-scripts.service` (about 2 minutes after
**Create**). Then:

VM instances → `agent-pg-vm` → **Edit** → Network interfaces → `default` → External IPv4 address **None** → **Save**.

![vm list](images/B05_vm_instances_list.png)

1. `agent-pg-vm`, e2-micro, running
2. **Internal IP** `10.128.0.2`: write it down, it is `DB_HOST` in Part 6
3. **External IP**: empty

![network interface](images/B06_vm_details_network.png)

> [!NOTE]
> No external IP: nobody on the internet can even try to log in to Postgres or SSH. The VM cannot download anything
> either, which is why the IP stays until the startup script is done.

---

## 3.4 Create the database user (SSH through IAP)

1. Secret Manager → **Create secret** `db-password`, value from a password manager or `openssl rand -hex 24`.
2. VM instances → `agent-pg-vm` → **SSH**: a terminal opens in the browser. Without a public IP it goes through
   Identity-Aware Proxy, allowed by `allow-ssh-from-iap`.
3. In that terminal:

```bash
sudo -u postgres psql
```
```sql
CREATE ROLE agent LOGIN;
\password agent              -- paste db-password twice (not echoed, not in the shell history)
CREATE DATABASE agent OWNER agent;
\l agent
\q
```

Output (PostgreSQL 17, Debian 13):
```text
CREATE ROLE
CREATE DATABASE
 Name  | Owner | Encoding | Locale Provider | Collate |  Ctype
-------+-------+----------+-----------------+---------+---------
 agent | agent | UTF8     | libc            | C.UTF-8 | C.UTF-8
```

> [!WARNING]
> **This database has no backup.** Deleting the VM or a broken disk loses every account and session. Fine for a
> lab. For data you keep, the cheapest step is a **snapshot schedule** on the disk (Compute Engine → **Snapshots** →
> *Snapshot schedules*, e.g. daily, keep 7 days): snapshots are incremental and billed per GB stored, a few cents a
> month for this database. Managed backups and high availability: Cloud SQL
> ([Going further](05_production.md#from-lab-to-production)).

<details>
<summary><b>gcloud equivalent of Part 3</b></summary>

```bash
gcloud compute instances create agent-pg-vm --zone=us-central1-a --machine-type=e2-micro \
  --image-family=debian-13 --image-project=debian-cloud \
  --boot-disk-size=30GB --boot-disk-type=pd-standard --tags=postgres \
  --no-service-account --no-scopes \
  --metadata-from-file=startup-script=deploy/postgres-vm-startup.sh
gcloud compute firewall-rules create allow-postgres-from-subnet --network=default --direction=INGRESS \
  --action=allow --rules=tcp:5432 --source-ranges=10.128.0.0/20 --target-tags=postgres
gcloud compute firewall-rules create allow-ssh-from-iap --network=default --direction=INGRESS \
  --action=allow --rules=tcp:22 --source-ranges=35.235.240.0/20 --target-tags=postgres
gcloud compute firewall-rules delete default-allow-ssh default-allow-rdp default-allow-icmp default-allow-internal

gcloud compute instances get-serial-port-output agent-pg-vm --zone=us-central1-a \
  | grep "Finished google-startup-scripts"                             # wait until this line appears
gcloud compute instances delete-access-config agent-pg-vm --zone=us-central1-a --access-config-name="external-nat"
gcloud compute instances list
# NAME         ZONE           MACHINE_TYPE  NETWORK_IP  NAT_IP  STATUS
# agent-pg-vm  us-central1-a  e2-micro      10.128.0.2          RUNNING

openssl rand -hex 24 | tr -d '\n' | gcloud secrets create db-password --data-file=-
gcloud compute ssh agent-pg-vm --zone=us-central1-a --tunnel-through-iap   # then the psql steps of 3.4
```
</details>

🤖 With a coding agent: [ai_assistant.md](ai_assistant.md) → prompt **Part 3**.

✅ **Check:** the VM list shows `agent-pg-vm`, e2-micro, an Internal IP and no External IP; the firewall list shows
only your two rules.

---

**Next →** [Part 4–6 · Image, secrets and deploy](03_deploy_cloud_run.md)
