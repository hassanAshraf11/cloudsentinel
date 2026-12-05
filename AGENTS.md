# CloudSentinel project instructions

These constraints apply to every phase and future session until the user explicitly changes them.

- The only authorized working directory is `/home/sons/sons/uni/cloud/CloudSentinel`. Keep all project files and changes here. Do not create, modify, delete, move or inspect unrelated files outside it.
- Never execute Git commands, initialize a repository, commit, push, pull, clone, stage files, create branches, or change global Git configuration. Do not interact with GitHub or any remote repository. Git operations require both project completion and explicit user authorization.
- Do not install system-wide packages or change the host operating system. Isolate application dependencies inside Docker.
- Use the existing Docker daemon and dedicated CloudSentinel resources. Do not modify containers, images, networks or volumes belonging to other projects.
- Do not create cloud resources or expose application services publicly. Ask for approval before operations requiring access beyond the authorized workspace or existing Docker daemon.
- Keep local development credentials in the private project `.env`. Never disclose secrets or include them in project documentation or build contexts.
- Use synthetic security events for initial testing, deterministic rules for detection, and a modular, secure architecture. Do not use machine learning.
- Implement only the approved phase. Stop at its boundary and wait for explicit approval before starting the next phase.
