Moving a live project onto the newer version of its kit (`golem kit`; kits/ in golem).
A kit fixes the project's stack, layout and checks; a newer minor or major version
changes them, and its changelog says how to move code across. golem has rewritten the
kit's own files already; this job moves the rest, then ships it staged, so the
Architect tries it on a preview before it goes live. Nothing the app does should
change unless the changelog says so.
