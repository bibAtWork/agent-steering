package overlap;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.util.ArrayList;
import java.util.List;
import org.jacoco.core.data.ExecutionDataReader;
import org.junit.platform.engine.TestExecutionResult;
import org.junit.platform.engine.support.descriptor.MethodSource;
import org.junit.platform.launcher.TestExecutionListener;
import org.junit.platform.launcher.TestIdentifier;

/**
 * Writes, for each JUnit Jupiter test, which JaCoCo probes of the production classes it ran. Only the Gradle task
 * testOverlap has it on its class path; scripts/lang/test_overlap.py reads the result.
 */
public final class PerTestCoverage implements TestExecutionListener {
  private final Path output = Path.of(System.getProperty("overlap.output"));
  private final Path classes = Path.of(System.getProperty("overlap.classes"));

  @Override
  public void executionStarted(TestIdentifier test) {
    if (measured(test)) {
      take(); // forget what ran before this test
    }
  }

  @Override
  public void executionFinished(TestIdentifier test, TestExecutionResult result) {
    if (measured(test) && test.getSource().orElse(null) instanceof MethodSource method) {
      String ran = String.join(",", probes(take()));
      try {
        Files.writeString(
            output,
            method.getClassName() + "\t" + method.getMethodName() + "\t" + ran + "\n",
            StandardCharsets.UTF_8,
            StandardOpenOption.CREATE,
            StandardOpenOption.APPEND);
      } catch (IOException error) {
        throw new UncheckedIOException(error);
      }
    }
  }

  private static boolean measured(TestIdentifier test) {
    return test.isTest() && test.getUniqueId().startsWith("[engine:junit-jupiter]");
  }

  /** Returns what the JaCoCo agent recorded since the last call, and resets it. */
  private static byte[] take() {
    try {
      Object agent = Class.forName("org.jacoco.agent.rt.RT").getMethod("getAgent").invoke(null);
      return (byte[])
          Class.forName("org.jacoco.agent.rt.IAgent")
              .getMethod("getExecutionData", boolean.class)
              .invoke(agent, true);
    } catch (ReflectiveOperationException error) {
      throw new IllegalStateException("the JaCoCo agent is not attached", error);
    }
  }

  private List<String> probes(byte[] data) {
    List<String> found = new ArrayList<>();
    try {
      ExecutionDataReader reader = new ExecutionDataReader(new ByteArrayInputStream(data));
      reader.setSessionInfoVisitor(session -> {});
      reader.setExecutionDataVisitor(
          entry -> {
            if (Files.exists(classes.resolve(entry.getName() + ".class"))) {
              boolean[] hit = entry.getProbes();
              for (int probe = 0; probe < hit.length; probe++) {
                if (hit[probe]) {
                  found.add(entry.getName() + "#" + probe);
                }
              }
            }
          });
      reader.read();
    } catch (IOException error) {
      throw new UncheckedIOException(error);
    }
    return found;
  }
}
