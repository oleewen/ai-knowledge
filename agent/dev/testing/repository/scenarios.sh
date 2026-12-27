# 保留编号文件供旧调用方使用。每个职责只映射到已有测试。
scenario_patterns() {
  case "$1" in
    model-version) echo 'test_model_version_01.py' ;;
    integration) echo 'test_*.py' ;;
    design-pin) echo 'test_cutover_01.py' ;;
    dependencies) echo 'test_cutover_02.py' ;;
    path-safety) echo 'test_cutover_03.py' ;;
    digest) echo 'test_cutover_04.py' ;;
    generation) echo 'test_cutover_05.py' ;;
    recovery) echo 'test_cutover_06.py' ;;
    entities) echo 'test_cutover_07.py' ;;
    identity) echo 'test_cutover_08.py' ;;
    checkers) echo 'test_cutover_09.py' ;;
    distribution) echo 'test_cutover_10.py' ;;
    upgrade) echo 'test_cutover_11.py' ;;
    cutover) echo 'test_cutover_*.py' ;;
    release) echo 'test_release.py test_release_skills.py' ;;
    architecture|compatibility) echo "test_$1.py" ;;
    repository) echo 'test_collaboration_contracts.py test_development.py test_engineering_packages.py test_ontology_module_boundaries.py' ;;
    install) echo 'test_task[23]_*.py test_task6_*.py test_ontology_generated.py' ;;
    ontology) echo 'test_ontology_generated.py' ;;
    authoring) echo 'test_task1_*.py' ;;
    consumers) echo 'test_task4_*.py' ;;
    validation) echo 'test_task5_*.py' ;;
    publish) echo 'test_task7_*.py test_release*.py' ;;
  esac
}
