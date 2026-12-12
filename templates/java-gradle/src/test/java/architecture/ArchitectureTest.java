package architecture;

import static com.tngtech.archunit.library.dependencies.SlicesRuleDefinition.slices;

import com.tngtech.archunit.core.importer.ImportOption;
import com.tngtech.archunit.junit.AnalyzeClasses;
import com.tngtech.archunit.junit.ArchTest;
import com.tngtech.archunit.lang.ArchRule;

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
}
