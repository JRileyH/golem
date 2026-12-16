Something failed before this step, and golem can't go on until it's fixed:

$problem

1. Find the cause. Reproduce it locally if you can: run the tests the output above
   says failed (just those, not the whole suite), or build the app the way the
   Dockerfile and the CI workflow do.
2. Fix the cause and commit. Don't skip, delete or weaken tests or the workflow
   to get a green build. Run the tests that failed again, and the tests for what
   your fix touched; CI runs the rest once golem pushes.
3. If the deployer rejected `deploy/compose.yml`, its rules are in
   skills/deploy.md. If the site didn't answer after deploying, the logs above
   (or `golem-deploy logs`) say why.
4. If golem's lint failed, the rule it checks and every file that breaks it are
   above: keep to the rule in each one. The lint is code, so the files are the
   whole story: it passes once they keep to it.
