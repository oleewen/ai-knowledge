"""Audited legacy paths -> (module path, accepted SHA-256 digests...).

Documents follow the 58567f8b -> a96fa582 moves, excluding dev fixtures.
Scripts include 58567f8b originals and 405fbd14 foundation copies / exact
agent_install_runtime_commands outputs (405fbd14 digest first). No Git or shell needed at runtime.
"""

# These 58567f8b originals have no equivalent runtime replacement. Remove only after verified archival.
PRESERVED = {
    "layouts/documents/session-path.md": "fc42026578dca77a8b8570b530d021928e0f6968fecddab818f34b291ee5470d",
    "semantics/ontology/schema.json": "23292be01c41ca8d97aea8f5202b1ae5b312f2f204cb018b8fd40914d0c44268",
    "semantics/ontology/schema.schema.json": "a8e9c4352cbb5dbda9a89aee499c587251500fdd3d16c9e3409e779ec0616850",
}

# Repository paths in the c548dc7f Git inventory, including retired targets.
GIT_TARGETS = {
    "protocols/routing/gates.md": (
        "agent/modules/core/collaboration/contracts/gates.md",
        "95c0c4a911d29968c0d4372a00a3680875f186c41a3d70a35f09906cab3acb17",
    ),
    "protocols/routing/skills.md": (
        "agent/skills/routing.md",
        "c21bb221104bc73b39e44169f998d11bd9f84548132a2cbe099ae2090594b25c",
    ),
    "layouts/documents/entry-files.md": (
        "agent/modules/core/writing/contracts/documents/entry-files.md",
        "7b6422b15b4cec78e89d30f7385b82cc46356e115c04e207fc3d7760f6faba17",
    ),
    "layouts/documents/markdown.md": (
        "agent/modules/core/writing/contracts/documents/markdown.md",
        "e515570280b5f2f5a7381527bf1803bfbc8538a0a24f99aec5580f723fb31a72",
    ),
    "layouts/knowledge/tree.md": (
        "agent/modules/knowledge/instance/contracts/storage.md",
        "dfed56e6f8a6502678d4bb32be10a9cf61f189b14e6e03247ae525f528515d58",
    ),
    "layouts/skills/skill-md.md": (
        "agent/modules/core/development/contracts/skills/skill-md.md",
        "4d025949476688a1d2b473086829c90cc631625c1d0c0f9d2418fdc7c241d6ff",
    ),
    "layouts/skills/tree.md": (
        "agent/modules/core/development/contracts/skills/tree.md",
        "f13461add9e8d69753067a2c8a91d2a5fbfaf9873b7ea699f990249871da0f60",
    ),
    "protocols/cycle/clarify.md": (
        "agent/modules/core/collaboration/contracts/clarify.md",
        "ba3b73fe23598fd478d3c8e55b0ff9b044a30e7e8cd9e43a32051be2f83fb285",
    ),
    "protocols/cycle/grilling.md": (
        "agent/modules/core/collaboration/contracts/grilling.md",
        "9ee36f00bdc4bbb616b822f807fbcce81dfcde35a7953af5aff8005208068f83",
    ),
    "protocols/cycle/light-flow.md": (
        "agent/modules/core/collaboration/contracts/light-flow.md",
        "595ad61a9affdd2fcf8716ae28658f7b86f7b0e014d5d13907aaff5106b100c5",
    ),
    "protocols/cycle/todo.md": (
        "agent/modules/core/collaboration/contracts/todo.md",
        "0b380616e36fd6414d39becf0659a719098a4bbd8e815220e33ec5a3491724a0",
    ),
    "protocols/cycle/unit-cycle.md": (
        "agent/modules/core/collaboration/contracts/unit-cycle.md",
        "d3688f83aacea6bbce2d501edc2f9035f46a8bcc73af4270a02f61e410918a1f",
    ),
    "protocols/engineering/git.md": (
        "agent/modules/core/engineering/contracts/git.md",
        "22f22e25c47f168c6026aa70c4fc7bc8b19d0ef839d97626fca4c9e07bfa79e2",
    ),
    "protocols/quality/audience.md": (
        "agent/modules/core/writing/contracts/audience.md",
        "0f0ddea95a4f8829fb6bf99cfb2bae610c85a7c4392fab9b65c456e3fa0d1f7d",
    ),
    "protocols/quality/simplify.md": (
        "agent/modules/core/writing/contracts/simplify.md",
        "b40d3ffe5851f759e0658a87efffe95467a6f0901c90c292606e890f04354374",
    ),
    "protocols/quality/write-as-fact.md": (
        "agent/modules/knowledge/authoring/contracts/write-as-fact.md",
        "1fa38da62190ff3184f8251634bd1d4dbca8ce75b22cc44fa6878b7ff01ff62d",
    ),
    "protocols/sdx/adr.md": (
        "agent/modules/sdx/decision/contracts/lifecycle.md",
        "7c515cb1bec1e54a1481c70472315dc69caa7298c8b5c1003443242f6d576a54",
    ),
    "rules/CONVENTIONS.md": (
        "agent/modules/core/engineering/contracts/CONVENTIONS.md",
        "4086739aba477402326878e27db6029a11dd0e6a82074ef75aac3220223063a2",
    ),
    "rules/coding/java-guidelines.md": (
        "agent/modules/core/engineering/contracts/coding/java-guidelines.md",
        "7b499d1af873d38a0d122ec23a8803910325cbbdabeed5a1248408068704c76d",
    ),
    "rules/coding/maven-guidelines.md": (
        "agent/modules/core/engineering/contracts/coding/maven-guidelines.md",
        "d2504ef8d87d6bbee978a3caf2f658d1b23e052d79cf446b9aaafd5c61fe2972",
    ),
    "rules/coding/project-structure.md": (
        "agent/modules/core/engineering/contracts/coding/project-structure.md",
        "4f1e6c42eb0e70478ed5b978aed208315c5e581979e0daf6ba449978185b4ff0",
    ),
    "rules/design/design-guidelines.md": (
        "agent/modules/core/engineering/contracts/design/design-guidelines.md",
        "529f3884d57f9af40b9f4a629b06bd4573396079a624c701283317ba570f720f",
    ),
    "rules/testing/testing-guidelines.md": (
        "agent/modules/core/engineering/contracts/testing/testing-guidelines.md",
        "8a1e50f74aa733a893981886b9424b15394c2343f7e9a00947b6477510904046",
    ),
    "scripts/docs-core.sh": (
        "agent/modules/core/foundation/scripts/lib/docs-core.sh",
        "f2711eedb80d10dd7c11f78652fcb6dfa5cca703594d30c2aadd7a767cf616ac",
    ),
    "scripts/lib/agent-layout.sh": (
        "agent/modules/core/foundation/scripts/lib/agent-layout.sh",
        "8d8092dae4e7923161b0fd6c14c1fc263debfdbb8ba25819846a6f8e58c242fe",
    ),
    "scripts/lib/agents.sh": (
        "agent/modules/core/foundation/scripts/lib/agents.sh",
        "9d4a7b4b8b5363ec7b2d32af6bde7023704a5dc2fb9a6f58ed72d5f2cfba6179",
    ),
    "scripts/lib/backup.sh": (
        "agent/modules/core/foundation/scripts/lib/backup.sh",
        "c2eb9bcaee423648e42ccd8ba3da63c4ca7c9fe485f10d8a31e61043541766ea",
        "f4837fda6eaba9b2f001c0225e8ea3819f40ecf97876df99aa11c07a3b699037",
    ),
    "scripts/lib/bash.sh": (
        "agent/modules/core/foundation/scripts/lib/bash.sh",
        "286e4c815801ecb85433eedeb99bc8e96800f75d3a298be7fd0078a4c9330d8f",
        "cdb4177ce725e48046f8463c7729f58a6d6d8de5c4c7b908f275063331d71a7e",
    ),
    "scripts/lib/docsconfig-fields.sh": (
        "agent/modules/core/foundation/scripts/lib/docsconfig-fields.sh",
        "5cad2a6f8ed67a46b2324d95ebdf6a9cbea05bc153db599991c5ac0289a45e81",
        "3ab27d97f79536951748e07fcb218fb3002bbba042445afb7b6a10496ae30f59",
    ),
    "scripts/lib/docsconfig-store.sh": (
        "agent/modules/core/foundation/scripts/lib/docsconfig-store.sh",
        "c8f71de12638e54428dd025336e7c48ba4ce72f0468e1e0e5951be6deae66c52",
        "378d8ef3cd7f309e8ed766821fc6b9d3fc2f8b80c9ea7dfedb54090f8331cbd9",
    ),
    "scripts/lib/docsconfig-workspace.sh": (
        "agent/modules/core/foundation/scripts/lib/docsconfig-workspace.sh",
        "778256ae447ba083b690831e7b14a190b58bbd48353a428c659d5cfd4bca7edc",
        "6293293dcbd2738274bc3263e78bc702abccada2179d020c28e1018a0a71eca3",
    ),
    "scripts/lib/docsconfig.sh": (
        "agent/modules/core/foundation/scripts/lib/docsconfig.sh",
        "040b5fdad8158e39261f4752f98684d0a0b8697b2776737f2598256d16d25b8a",
        "1b0ea5855cd74a45ae57d9b5636a695b378c2603f7a0aca8158903f703d42f6c",
    ),
    "scripts/lib/file-io.sh": (
        "agent/modules/core/foundation/scripts/lib/file-io.sh",
        "7c97669382c36d0fd8b04aca37c031c76e1c333c3ef026dbc0d13bd69e61caab",
        "ee1e818d9b63804996a3b48511dba05c1fb564f9ca99a68f013e758ac32fba0e",
    ),
    "scripts/lib/function_labels.sh": (
        "agent/modules/core/foundation/scripts/lib/function_labels.sh",
        "c837f8f6df5305783b58483f552059194bdea61d041eb7a4fd8684cc5f6538d6",
        "2ee40f32bf8fbe953f37df3849fd39950bd46f3d5149299b0fc6d751042bbc1d",
    ),
    "scripts/lib/git-remote.sh": (
        "agent/modules/core/foundation/scripts/lib/git-remote.sh",
        "8aa2a2c60d6b939a64cf2d72bdc90e166e6ec34b40ac3e5d5c501a1254df702b",
        "22118fbbc03d2ba8373903c631873eb3c3790a927167e4b13ea62a28305de4ac",
    ),
    "scripts/lib/knowledge-link-paths.sh": (
        "agent/modules/core/foundation/scripts/lib/knowledge-link-paths.sh",
        "4838764233001dbe65c8c416f1a03a50fc758d05ef1b3e0dee4fae414e5f3463",
    ),
    "scripts/lib/knowledge-links-yaml.sh": (
        "agent/modules/core/foundation/scripts/lib/knowledge-links-yaml.sh",
        "ebcb1a2a15806c05a6045ed18ef57e1dfea19b2538e67aff6b1daf51356b1088",
        "02bb10756f6feda583d2dd0b71b3257707b2092c63c30a6b4c6a3a92dafca604",
    ),
    "scripts/lib/knowledge-links.sh": (
        "agent/modules/core/foundation/scripts/lib/knowledge-links.sh",
        "dee409284b12f211210a532de5e20ba51376e4b5a0573a39f6d88628d55f6e59",
    ),
    "scripts/lib/log-io.sh": (
        "agent/modules/core/foundation/scripts/lib/log-io.sh",
        "c6291e1f6f13a9125166b57b048e34c1b5037eba526048946a000d89665e786a",
    ),
    "scripts/lib/logging.sh": (
        "agent/modules/core/foundation/scripts/lib/logging.sh",
        "08801da188d566358cc3e9449222d097fba548ab5ea7acecfef5d05bf22e0cfa",
        "f5b3ab5c289258aa5f41d96f49517e8726be236e2d628c8297a44bcc3669dee9",
    ),
    "scripts/lib/manifest.yaml": (
        "agent/modules/core/foundation/scripts/lib/manifest.yaml",
        "a3391facfea5cb5bccd6b8ec3dfd8025e14b16ed1cba19204f5910dc00153458",
    ),
    "scripts/lib/path.sh": (
        "agent/modules/core/foundation/scripts/lib/path.sh",
        "aa33bb13e3719766a55cb607e9bef42f923c9a635c3f0e39d18d54add8021af1",
        "4e2a93674f7046c956305c2dc691b87f3f1120def1d3208b86ce71971e604677",
    ),
    "scripts/lib/resolve.sh": (
        "agent/modules/core/foundation/scripts/lib/resolve.sh",
        "3042acfff9016356c67e655b7bf059dbb918858cb4d277bc7d8adf788ca0504b",
        "896f7472f9ac86df3211f12354c160e2231af733acc010abb8d8393068afab75",
    ),
    "scripts/lib/rewrite.sh": (
        "agent/modules/core/foundation/scripts/lib/rewrite.sh",
        "ea427ddfe359867fb624539df2cce5a6d0bd3cd06ec83e932194f5efffb6fb97",
    ),
    "scripts/lib/runtime-paths.sh": (
        "agent/modules/core/foundation/scripts/lib/runtime-paths.sh",
        "7e2ef0e5a615b3d3097a22373c5b684cca94163d180d9265bc27777eec9ead34",
    ),
    "scripts/lib/slot-softlink.sh": (
        "agent/modules/core/foundation/scripts/lib/slot-softlink.sh",
        "13c2096e2477db8c1290d031b1aa1d984f391b5c401c36b0c310b395dbb865f5",
    ),
    "scripts/lib/version.sh": (
        "agent/modules/core/foundation/scripts/lib/version.sh",
        "5a5ce55c32e66efde73c315457e3976dec419608bcf58eae84bcc35fc5600ab2",
        "98024ba7be751ded50176aa65a2744d34ca5fb4e4c0cba9524c7eeff0a14fd58",
    ),
    "scripts/tools/federation-link/docs-link.sh": (
        "agent/modules/knowledge/federation/docs-link.sh",
        "df91ad512238b3341e075ebf731f98a61638a2eb1a6b16acba88390ed4c07421",
    ),
    "scripts/tools/federation-write.py": (
        "agent/modules/knowledge/federation/federation-write.py",
        "0b0a3d45794ba89d0a20d0ce763e8a3dd5fe17e518a2ee320b31bb4760934d51",
        "d9c1c3f8aaad6556d8f0d50147e6d86c9eda05a4bd95453673ee59a4bb42a8f8",
    ),
    "scripts/tools/function_labels.py": (
        "agent/modules/sdx/architecture/labels.py",
        "e595d87f77278eb8f1df843462fe9a578cba0f71af2ab7d0523964de7c7491e7",
        "fcf7dfeb825ad464439f0aa1947a6455f77cc1eb721f3e9625d9588a45b334e5",
    ),
    "scripts/tools/knowledge-evidence.py": (
        "agent/modules/knowledge/instance/cli/scripts/knowledge-evidence.py",
        "6ba062f8cf6f8d3541690f4089dc44e1b5f25b3a34acbb36b82f81f019b0f2eb",
        "b38430fd94bcdb5ab1b0c8f009e3280f633a6292bdc3e7d2f41c92b35c0fe233",
    ),
    "scripts/tools/upgrade-compat.py": (
        "agent/modules/platform/distribution/upgrade/upgrade-compat.py",
        "964a12fffdd275fb7a388461c1830cf28172da870e660ca04791f27f4d499bc5",
        "445cd2ec13307c52168513bae37e27b9e6b48925054bc072aa5bda81fafa0e7d",
    ),
    "scripts/tools/validate-knowledge.sh": (
        "agent/modules/knowledge/instance/cli/scripts/validate-knowledge.sh",
        "40a4845156dd2e057ef0a24f9c7a4b3cab2e37fd078a9934669f8a700c200ca7",
        "cf68549bf70fec47010a4ae6e515ec4acf33209b5a2adc6f69495b8455b32b5a",
    ),
    "scripts/tools/validate-ontology.sh": (
        "agent/modules/knowledge/ontology/cli/scripts/validate-ontology.sh",
        "51bd4da8d945e31ca994724bbf5a28ed369d18a6594fdf921c78227c0c3f2612",
        "fcb59cb2326b185b5d16269e662c130979a703d0e55efcebf2d1dcf573bf433b",
    ),
    "scripts/tools/validate_knowledge.py": (
        "agent/modules/knowledge/instance/cli/scripts/validate_knowledge.py",
        "dbd7f6dec46307088e7f55b2bef4c980b1f4b7a1d3e46b5f1e5b721284ab4cfa",
        "9da02c8e60a72fc1122399f5133fafd3c703d44465f6c54e0c93d80cc32b9ea5",
    ),
    "semantics/adr/adr.md": (
        "agent/modules/sdx/decision/contracts/adr.md",
        "e2bffa6e81cd097ba4a2a478867c837c47ad8ca84ad41bd2942722ca988c5c45",
    ),
    "semantics/governance/architecture.md": (
        "agent/modules/core/engineering/contracts/architecture.md",
        "fbea36d018b8a64f3f35dd2453ec2f5da57facaf32e7879092e77f4226414b70",
    ),
    "semantics/governance/glossary.md": (
        "agent/modules/knowledge/ontology/model/contracts/glossary.md",
        "25f0b19bc52680f4ce4fb35be3fd2a3af7bace527eb6393cc1ad287f33857caf",
    ),
    "semantics/governance/governance.md": (
        "agent/modules/knowledge/ontology/model/contracts/governance.md",
        "38f23ccfc6c7d4ee0ebb0c869d314d9a22f5fa06647c20d75b6d820e433e9a56",
    ),
    "semantics/governance/naming.md": (
        "agent/modules/knowledge/instance/contracts/identity.md",
        "378a13800bc16d80a8e53f70e1e863d39d8659916470a4b7f7b2a19f2c932d0c",
    ),
    "semantics/governance/principles.md": (
        "agent/modules/knowledge/ontology/model/contracts/principles.md",
        "de69a9791bbaba8e9678e953a5e9aa8e21010f37ca2b7ec024041ff33be4ee3a",
    ),
    "semantics/linking/federation.md": (
        "agent/modules/knowledge/federation/contracts/federation.md",
        "88fc5f48328dbabaedadd637370f616a587b472f8bcb90e1f076cb91712c45e4",
    ),
    "semantics/ontology/capabilities.json": (
        "agent/modules/knowledge/ontology/model/generated/capabilities.json",
        "fb792224b68461e6c1c45dc9e52e236afd878ee0860d2d22e1c633a9ccc05e6d",
    ),
    "semantics/ontology/profile.schema.json": (
        "agent/modules/knowledge/ontology/model/generated/profile.schema.json",
        "d1e92d45ff9b2534375c74bc6694a05f1e9edcfe0a60e4baf946c58f0f423eb5",
    ),
    "semantics/quality/profile.md": (
        "agent/modules/knowledge/instance/contracts/profile.md",
        "37783fb67fd04832eb7086c336b8fde3460f8d4bd230767bec5894535c1746fd",
    ),
    "semantics/quality/validation.md": (
        "agent/modules/platform/validation/contracts/quality.md",
        "591a4cb56457b41d8254989f0ec342c203308fbb228adeb1b68b945d170ea72d",
    ),
    "semantics/schema/okf.md": (
        "agent/modules/knowledge/instance/contracts/okf.md",
        "ad6b09f5fdf826a958e9c973616fb804014388164c9ab41e0b5ac1e6558d7fbd",
    ),
    "semantics/schema/ontology/shapes.ttl": (
        "agent/modules/knowledge/ontology/model/generated/shapes.ttl",
        "7ddb646b94a7ed46f2d39f478ce2d8d120a770b3f03e59c8c6418456107f7c69",
    ),
    "semantics/schema/ontology/vocabulary.ttl": (
        "agent/modules/knowledge/ontology/model/generated/vocabulary.ttl",
        "7f15213f406da08890ae5dbecbda3d19e059f4e1a6606c9fb713ffebc723cfa9",
    ),
    "semantics/schema/overview.md": (
        "agent/modules/knowledge/instance/contracts/overview.md",
        "34e8135bac0b2b9855d85c45f8fa4dce68bd6e50f3a6fd9b9fa7ab4ec83adb25",
    ),
    "semantics/schema/perspective-meta.md": (
        "agent/modules/knowledge/instance/contracts/perspective-meta.md",
        "87134699c09832810e95a247b6ab2488f2297ab66029c9d531233d0ddc330db8",
    ),
    "semantics/schema/relations.md": (
        "agent/modules/knowledge/ontology/model/contracts/relations.md",
        "79e58178ac7b057293803ef07db4d41063ef052be79bd00e2a9f565bf3fe7448",
    ),
}

# The legacy planner consumes store-relative destinations, never Git paths.
HISTORY = {
    old: (target.removeprefix("agent/"), *digests)
    for old, (target, *digests) in GIT_TARGETS.items()
}
