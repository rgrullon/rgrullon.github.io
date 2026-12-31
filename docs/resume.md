# Ramon A. Grullon

**Senior Cloud Engineer** · Tampa, FL · [rgrullon1@gmail.com](mailto:rgrullon1@gmail.com) · [LinkedIn](https://www.linkedin.com/in/ramon-grullon1) · [GitHub](https://github.com/rgrullon)

[:material-file-download-outline: Download PDF](resume.pdf){ .md-button }

Infrastructure engineer with 17+ years running production private clouds on OpenStack (Kolla-Ansible), Ceph, Kubernetes and Linux. Deploys and upgrades clouds, keeps distributed storage healthy, resolves production incidents end to end, and builds the monitoring and automation that make operations predictable. Covers the security side of operations too: vulnerability response, host forensics and access hardening. US Marine Corps veteran and CISSP, now expanding into CI/CD, infrastructure as code, GitOps and AI-assisted operations, and [learning in public](index.md).

<div class="ll-stats">
<div><span>17+</span>years in infrastructure</div>
<div><span>100+</span>customer cloud onboardings</div>
<div><span>85%</span>of LB and proxy issues fixed within a day</div>
<div><span>20%</span>faster OpenStack deployments</div>
</div>

## Experience

### Senior Cloud Engineer · OpenMetal

*Sep 2023 – Present*

- Deploy, upgrade and harden production OpenStack clouds with Kolla-Ansible for enterprise customers, across compute, networking, block storage, images, identity and load balancing.
- Run the Ceph clusters behind them: OSD lifecycle, CRUSH and placement-group tuning, rebalancing, capacity planning and safe decommissioning.
- Resolve production incidents across Nova, Neutron, Glance, Keystone, Octavia, Cinder and Horizon, from first symptom to root cause and customer-ready findings.
- Review vulnerability assessments and coordinate the response across customer clouds: confirm what's exposed, contain it, notify customers, and plan patching around production.
- Investigate security events on cloud hosts: collect and centralize evidence, build timelines from logs, and write findings that customers and engineers can act on.
- Tighten access to cloud control planes with host firewall allow-lists and custom least-privilege OpenStack roles.
- Built a cloud health tool that reports OpenStack service state and resource use in real time, giving engineers one view of a cloud during triage.
- Wrote the runbook for Keystone single sign-on with Microsoft Entra ID over OIDC, then turned it into a reusable playbook for customer federation rollouts.
- Building an AI-assisted OpenStack and Ceph triage assistant, tested on a lab cloud.
- Completed 100+ pre-sales configurations and onboardings: provisioning, custom builds, reference documentation and customer training.

### Cloud Support Engineer · Arrikto

*May 2022 – Jun 2023*

- Designed and rolled out a Prometheus, Loki and Grafana observability pipeline (metrics, logs, dashboards and alerting) across every production SaaS deployment.
- Delivered 5+ Kubeflow proofs of concept on AWS in under three months, working with customer engineers, architects and ML teams through integration.

### Senior Technical Support Engineer · Grafana Labs

*Apr 2021 – May 2022*

- Standardized diagnostics for load balancer and proxy issues, resolving 85% of them within one day.
- Configured enterprise authentication (OAuth, SAML, LDAP, Okta) for Grafana Cloud and on-premises customers.
- Traced API and Kubernetes networking problems through the network stack and partnered with engineering on root-cause analysis for fixes and features.

### Cloud Engineer · Canonical

*Feb 2016 – Apr 2021 · Dedicated Services and Cloud Reliability*

- Automated provisioning across 5 large-scale OpenStack environments, cutting deployment time 20% over two years.
- Resolved 40+ major issues across OpenStack, Kubernetes and Ceph, averaging under a day to resolution.
- Deployed and operated production OpenStack clouds on the Cloud Reliability team, extending operations tooling to make managed services more stable.
- Advised customers on Linux hardening, identity (SSSD, LDAP), TCP/IP networking and KVM/libvirt virtualization.

### Network and Distributed Systems Engineer · The MITRE Corporation

*Jul 2010 – Feb 2016*

- Led cloud architecture for federal sponsors' migrations, cutting deployment time 30% with OpenStack, Ansible, Puppet and Python.
- Managed a classified lab of 25+ servers, 100 VMs, 11 switches and 50 TB of storage as lab manager and data transfer officer.
- Researched cyber event analytics to detect and respond to attacks.

### Satellite & Data Network Specialist · US Marine Corps

*Jan 2005 – Jul 2010 · Camp Lejeune, NC · deployed to Iraq, 2007*

- Ran satellite WAN and secure data links for mission-critical operations on classified and unclassified networks, keeping deployed units connected.

## Skills

| Area | Tools |
| --- | --- |
| Cloud and virtualization | OpenStack (Nova, Neutron, Cinder, Glance, Keystone, Octavia, Horizon), Kolla-Ansible, Kubernetes, Docker, KVM/libvirt, LXD, AWS, GCP, Azure |
| Storage | Ceph (BlueStore, RGW, CRUSH, PG autoscaler), capacity planning |
| Observability | Prometheus, Grafana, Loki, dashboards and alerting |
| Networking | TCP/IP, Neutron/OVS L3, VRRP, IPsec VPN, load balancing (Octavia) |
| Security | Vulnerability assessment and response, host forensics, log analysis, nftables, RBAC policy, Barbican, TLS, Linux hardening |
| Identity | Keystone federation (OIDC, SAML), MFA, Entra ID, Okta, OAuth, LDAP/SSSD |
| Automation | Python, Bash, Ansible, Terraform, CI/CD · **building now:** GitHub Actions, Helm, Argo CD ([progress](skills.md)) |

## Projects

- **This site:** a self-updating learning log with a schedule that adjusts to my progress, a calendar feed and phone reminders. Python, Zensical, GitHub Actions, GitHub Pages. [Source](https://github.com/rgrullon/rgrullon.github.io)
- More on the [Projects](projects/index.md) page as the program goes on, each with code, tests and a write-up.

## Education

- **M.S. Cloud Architecture** · University of Maryland Global Campus · 2025
- **B.S. Cyber Security** · University of Maryland Global Campus · 2018

## Certifications

ISC2 CISSP · OpenStack Certified Administrator (COA) · CSA CCSK · CompTIA Security+ · CompTIA Linux+
