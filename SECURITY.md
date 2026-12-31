# Security

## Reporting a problem

Use the **Security** tab and **Report a vulnerability** if available. Otherwise, contact the maintainers through the profiles in the [team section](README.md#team) and request a private channel. Keep credentials, account identifiers, logs and reproduction details out of public issues.

## Running the lab

- Use a dedicated test account with temporary credentials. Check the caller, region, cluster and affected resources before any deployment, interruption or teardown.
- Read the [operator policies](iam/) before granting access. The lab uses broad EKS and FIS permissions. Scope them to the resources you manage before reuse.
- Keep the service and monitoring interfaces private. The application exposes node metadata and a CPU load generator. Use loopback for local access.
- Keep Terraform state, credentials, kubeconfigs and personal environment files outside version control. Inspect screenshots, media and exported logs separately before sharing.
- Run `make check` with Gitleaks installed before pushing. To scan local Git history, use `gitleaks git --redact --log-opts=--all .`. If credentials become exposed, revoke or rotate them immediately.
- Follow the [cleanup procedure](docs/runbook.md) after each experiment. Review any resources reported by `make leftovers`.

The experiments used a single system node and public subnets. For production, review network isolation, availability across zones, IAM scope, image provenance and capacity limits.
