package architecture;

import static com.tngtech.archunit.lang.syntax.ArchRuleDefinition.methods;

import com.tngtech.archunit.core.domain.JavaMethod;
import com.tngtech.archunit.core.domain.JavaMethodCall;
import com.tngtech.archunit.core.importer.ImportOption;
import com.tngtech.archunit.junit.AnalyzeClasses;
import com.tngtech.archunit.junit.ArchTest;
import com.tngtech.archunit.lang.ArchCondition;
import com.tngtech.archunit.lang.ArchRule;
import com.tngtech.archunit.lang.ConditionEvents;
import com.tngtech.archunit.lang.SimpleConditionEvent;
import java.util.Optional;
import java.util.Set;

// An approved scenario is only as strong as its Then steps: each must call an assertion, directly
// or through a method of its own class. Replace com.example with your base package.
@AnalyzeClasses(packages = "com.example", importOptions = ImportOption.OnlyIncludeTests.class)
class StepDefinitionTest {
  private static final Set<String> ASSERTIONS =
      Set.of(
          "org.junit.jupiter.api.Assertions",
          "org.assertj.core.api.Assertions",
          "org.hamcrest.MatcherAssert");

  @ArchTest
  static final ArchRule THEN_STEPS_ASSERT =
      methods()
          .that()
          .areAnnotatedWith("io.cucumber.java.en.Then")
          .should(callAnAssertion())
          .allowEmptyShould(true);

  private static ArchCondition<JavaMethod> callAnAssertion() {
    return new ArchCondition<>("call an assertion") {
      @Override
      public void check(JavaMethod method, ConditionEvents events) {
        if (!asserts(method, 2)) {
          String message = method.getFullName() + " asserts nothing";
          events.add(SimpleConditionEvent.violated(method, message));
        }
      }
    };
  }

  private static boolean asserts(JavaMethod method, int depth) {
    for (JavaMethodCall call : method.getMethodCallsFromSelf()) {
      if (ASSERTIONS.contains(call.getTargetOwner().getName())) {
        return true;
      }
      if (depth > 0 && call.getTargetOwner().equals(method.getOwner())) {
        Optional<JavaMethod> target = call.getTarget().resolveMember();
        if (target.isPresent() && asserts(target.get(), depth - 1)) {
          return true;
        }
      }
    }
    return false;
  }
}
