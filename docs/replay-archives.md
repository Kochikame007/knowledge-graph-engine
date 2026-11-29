# Reproducible local archives

The copies below were verified against fresh `git archive` output for the named commit on 29 November 2026. They are rebuildable and belong in ignored scratch storage. The surrounding run directories retain their unique scripts, logs, graphs and source checkouts.

To recreate an archive, create its parent directory and run `git archive --format=tar --output=<archive-path> <commit>` from the KGE repository. For an extracted directory, create the directory and unpack that commit's tar there with `tar -xf <archive-path> -C <directory>`. Use the destination named by the reproduction instructions and confirm the pin before running an audit.

| Local scratch path | Commit |
|---|---|
| `demo-output/b2r2/p` | `0ff08bcd5b1b0a08875c98b0496dde4f0907d9a1` |
| `demo-output/b2r2/p.tar` | `0ff08bcd5b1b0a08875c98b0496dde4f0907d9a1` |
| `demo-output/bench-02r-qe/pin` | `6eabb5d8bfdcc4f6428f0e5ba4a5e2d5ccac6575` |
| `demo-output/bench-02r-qe/pin.tar` | `6eabb5d8bfdcc4f6428f0e5ba4a5e2d5ccac6575` |
| `demo-output/dirqa/candidate.tar` | `318e61ad65fbcf312aae902fc16617ceeba23620` |
| `demo-output/dirqa/p` | `318e61ad65fbcf312aae902fc16617ceeba23620` |
| `demo-output/ifq/p` | `ace40e4c8e3701d0a9bf865b34f3e00d178f3bfc` |
| `demo-output/ifq/p.tar` | `ace40e4c8e3701d0a9bf865b34f3e00d178f3bfc` |
| `demo-output/ifqa/p` | `1b76c87a4c9169bdb8abb517c644639b49f8e2e9` |
| `demo-output/ifqa/p.tar` | `1b76c87a4c9169bdb8abb517c644639b49f8e2e9` |
| `demo-output/ifqd/p` | `140f822552d744be9d51668ef1f821a0ebbd8d32` |
| `demo-output/ifqd/p.tar` | `140f822552d744be9d51668ef1f821a0ebbd8d32` |
| `demo-output/ifql/p` | `47e57bafaf9484681e4ae0fec336e764e75f9412` |
| `demo-output/ifql/p.tar` | `47e57bafaf9484681e4ae0fec336e764e75f9412` |
| `demo-output/int-02-qe-strict/pin` | `44c844b5eccf74289cd2f4e2e95ee0684da199af` |
| `demo-output/int-02-qe-strict/pin.tar` | `44c844b5eccf74289cd2f4e2e95ee0684da199af` |
| `demo-output/int-02-qe/pin` | `ec614acf72bc0b1e379cc9a15221dd9a4d815f11` |
| `demo-output/int-02-qe/pin.tar` | `ec614acf72bc0b1e379cc9a15221dd9a4d815f11` |
| `demo-output/ise-fix/candidate.tar` | `2d841337fac6409d691eb540a68bd6927f9a7463` |
| `demo-output/ise-fix/p` | `2d841337fac6409d691eb540a68bd6927f9a7463` |
| `demo-output/ise/p` | `b4da26bdd13be3c994acebe326ddbf43eb8513a4` |
| `demo-output/ise/p.tar` | `b4da26bdd13be3c994acebe326ddbf43eb8513a4` |
| `demo-output/nestqa/candidate.tar` | `9219daf43c834081a9ad5fa38d24a47f7a321608` |
| `demo-output/nestqa/p` | `9219daf43c834081a9ad5fa38d24a47f7a321608` |
| `demo-output/obcmpqa/candidate.tar` | `65d6f4c11ad9db486b590538806ad3f34a79465d` |
| `demo-output/obcmpqa/p` | `65d6f4c11ad9db486b590538806ad3f34a79465d` |
| `demo-output/online-boutique-supervised-qe/engine-pin` | `44c844b5eccf74289cd2f4e2e95ee0684da199af` |
| `demo-output/online-boutique-supervised-qe/engine-pin.tar` | `44c844b5eccf74289cd2f4e2e95ee0684da199af` |
| `demo-output/payauthqe/candidate.tar` | `7c43d36cf8a85219e76713cee0eb2575afc8f467` |
| `demo-output/payauthqe/p` | `7c43d36cf8a85219e76713cee0eb2575afc8f467` |
| `demo-output/payclassqe/candidate.tar` | `40260c26b77b40151f7ad5f982179b9584e1d71b` |
| `demo-output/payclassqe/p` | `40260c26b77b40151f7ad5f982179b9584e1d71b` |
| `demo-output/payconsumerqe/p` | `2a23787e6ca2152c3e658f55c9e9ddd38d8f3fd5` |
| `demo-output/payconsumerqe/pin.tar` | `2a23787e6ca2152c3e658f55c9e9ddd38d8f3fd5` |
| `demo-output/payctorqe/candidate.tar` | `ab7a2e32a5fba86a54f4c1e53e5bdb61924b5967` |
| `demo-output/payctorqe/p` | `ab7a2e32a5fba86a54f4c1e53e5bdb61924b5967` |
| `demo-output/payeligqe/p` | `32bd10a208738f809dbadef05a26847e6c56a092` |
| `demo-output/payeligqe/pin.tar` | `32bd10a208738f809dbadef05a26847e6c56a092` |
| `demo-output/payfixqe/candidate.tar` | `4577edb0962c21a49a7960d584cce4c678e2291b` |
| `demo-output/payfixqe/p` | `4577edb0962c21a49a7960d584cce4c678e2291b` |
| `demo-output/paylexqe/candidate.tar` | `82bce4a88dd87e37488f11dca154b7547625c8a4` |
| `demo-output/paylexqe/p` | `82bce4a88dd87e37488f11dca154b7547625c8a4` |
| `demo-output/paylocalqe/p` | `46e15af268c6b67d4a9e59dea079e3ee5b1f32dd` |
| `demo-output/paylocalqe/source.tar` | `46e15af268c6b67d4a9e59dea079e3ee5b1f32dd` |
| `demo-output/paymarkerqe/p` | `174f7a3903472360a47d57b036c5eec563fc1262` |
| `demo-output/paymarkerqe/pin.tar` | `174f7a3903472360a47d57b036c5eec563fc1262` |
| `demo-output/payqe/candidate.tar` | `a7fb90804f04a60519081b2bfa78e75f76fa110b` |
| `demo-output/payqe/p` | `a7fb90804f04a60519081b2bfa78e75f76fa110b` |
| `demo-output/payreachqe/candidate.tar` | `b696c125076bcda200ab108eaec6a67cda687f5c` |
| `demo-output/payreachqe/p` | `b696c125076bcda200ab108eaec6a67cda687f5c` |
| `demo-output/payreturnqe/candidate.tar` | `bd8127ebdfad7f6a0f4bff7537ae8b0278424c28` |
| `demo-output/payreturnqe/p` | `bd8127ebdfad7f6a0f4bff7537ae8b0278424c28` |
| `demo-output/payshadowqe/candidate.tar` | `714862fa8cddfa36e6d4f26ef533c81c2144fe99` |
| `demo-output/payshadowqe/p` | `714862fa8cddfa36e6d4f26ef533c81c2144fe99` |
| `demo-output/qa-2026-11-28/engine-bca393e` | `bca393ecb395f56ae215d02efd8a86a8d2e236b9` |
| `demo-output/qa-2026-11-28/engine-bca393e.tar` | `bca393ecb395f56ae215d02efd8a86a8d2e236b9` |
| `demo-output/semqa/candidate.tar` | `1391028c4b49255540cf51458251f173c43eee85` |
| `demo-output/semqa/p` | `1391028c4b49255540cf51458251f173c43eee85` |
