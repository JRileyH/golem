Moving a live project onto another kit (`golem kit`; kits/ in golem), or a kit-less one
onto its first: a rebuild on the new kit's starter. A rebuild's risk is quietly losing
what the app did, so what it does now is recorded first as behaviour checks the rebuilt
app must pass, and the Architect checks that list before anything is rebuilt. The change
is staged: the Architect tries the rebuilt app on a preview, on a copy of the live data,
and the project is on its new kit once they promote it.
