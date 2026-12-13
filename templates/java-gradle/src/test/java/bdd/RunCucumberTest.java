package bdd;

import static io.cucumber.junit.platform.engine.Constants.GLUE_PROPERTY_NAME;
import static io.cucumber.junit.platform.engine.Constants.PLUGIN_PROPERTY_NAME;

import org.junit.platform.suite.api.ConfigurationParameter;
import org.junit.platform.suite.api.IncludeEngines;
import org.junit.platform.suite.api.SelectClasspathResource;
import org.junit.platform.suite.api.Suite;

// Runs every scenario in src/test/resources/features. Step definitions live in <base package>.bdd
// (code-owned by the architect); replace com.example with your base package.
// The message report feeds the per-scenario results of scripts/verify.sh: do not remove it.
@Suite(failIfNoTests = false)
@IncludeEngines("cucumber")
@SelectClasspathResource("features")
@ConfigurationParameter(key = GLUE_PROPERTY_NAME, value = "com.example.bdd")
@ConfigurationParameter(key = PLUGIN_PROPERTY_NAME, value = "message:build/cucumber/run.ndjson")
@ConfigurationParameter(key = "cucumber.publish.quiet", value = "true")
class RunCucumberTest {}
