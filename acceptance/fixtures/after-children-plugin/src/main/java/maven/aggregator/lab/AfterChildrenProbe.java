// SPDX-License-Identifier: Apache-2.0
package maven.aggregator.lab;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.util.ArrayList;
import java.util.List;
import org.apache.maven.api.Project;
import org.apache.maven.api.di.Inject;
import org.apache.maven.api.plugin.annotations.After;
import org.apache.maven.api.plugin.annotations.Mojo;

@Mojo(name = "probe")
@After(phase = "package", type = After.Type.CHILDREN)
public class AfterChildrenProbe implements org.apache.maven.api.plugin.Mojo {
    @Inject
    private Project project;

    @Override
    public void execute() throws IOException {
        Path base = project.getBasedir();
        List<String> seen = new ArrayList<>();
        for (String child : List.of("a", "b")) {
            if (Files.isRegularFile(base.resolve(child).resolve("target/contribution.txt"))) {
                seen.add(child);
            }
        }
        Path output = base.resolve("target/probe.txt");
        Files.createDirectories(output.getParent());
        Files.writeString(output, String.join(",", seen) + "\n", StandardOpenOption.CREATE, StandardOpenOption.APPEND);
    }
}
