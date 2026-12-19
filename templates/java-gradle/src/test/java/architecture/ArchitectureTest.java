package architecture;

import static com.tngtech.archunit.lang.syntax.ArchRuleDefinition.classes;
import static com.tngtech.archunit.library.Architectures.onionArchitecture;
import static com.tngtech.archunit.library.dependencies.SlicesRuleDefinition.slices;
import static com.tngtech.archunit.library.plantuml.rules.PlantUmlArchCondition.Configuration.consideringOnlyDependenciesInAnyPackage;
import static com.tngtech.archunit.library.plantuml.rules.PlantUmlArchCondition.adhereToPlantUmlDiagram;

import com.tngtech.archunit.core.importer.ImportOption;
import com.tngtech.archunit.junit.AnalyzeClasses;
import com.tngtech.archunit.junit.ArchTest;
import com.tngtech.archunit.lang.ArchRule;
import java.nio.file.Paths;

// Replace com.example with your base package.
// Existing code base with violations: wrap a rule in FreezingArchRule.freeze(...), set
// freeze.store.default.allowStoreCreation=true for one run, commit archunit_store/ and set it back
// (architect approval and an ADR). Frozen rules fail when no store exists, so new projects stay
// unfrozen.
@AnalyzeClasses(packages = "com.example", importOptions = ImportOption.DoNotIncludeTests.class)
class ArchitectureTest {

  @ArchTest
  static final ArchRule NO_PACKAGE_CYCLES =
      slices().matching("com.example.(*)..").should().beFreeOfCycles();

  // DDD layering (docs/STEERING.md section 3): the domain depends on nothing outside it, the
  // application only on the domain, and adapters (infrastructure) never on each other. Replace the
  // packages with yours; layers that do not exist yet may stay empty.
  @ArchTest
  static final ArchRule ONION_ARCHITECTURE =
      onionArchitecture()
          .domainModels("com.example.domain.model..")
          .domainServices("com.example.domain.service..")
          .applicationServices("com.example.application..")
          .adapter("persistence", "com.example.adapter.persistence..")
          .adapter("web", "com.example.adapter.web..")
          .withOptionalLayers(true);

  // The building-block diagram of the arc42 document is the rule for this project: every class
  // belongs to a component (<<package..>>), and a dependency between components needs an arrow.
  // The diagram is architect-approvable, like this file (scripts/lang/protected.txt).
  @ArchTest
  static final ArchRule FOLLOWS_THE_BUILDING_BLOCK_DIAGRAM =
      classes()
          .should(
              adhereToPlantUmlDiagram(
                  Paths.get("docs/architecture/diagrams/building-blocks.puml"),
                  consideringOnlyDependenciesInAnyPackage("com.example..")));
}
