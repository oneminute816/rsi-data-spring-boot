package com.horsecoder.common.whuTalent.core.flow.bench;

import com.fasterxml.jackson.databind.JsonNode;
import java.io.IOException;
import java.util.LinkedHashMap;
import java.util.Map;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("api/bench")
public class BenchCatalogController {
    private final SpreadsheetBenchRunner runner;

    public BenchCatalogController(SpreadsheetBenchRunner runner) {
        this.runner = runner;
    }

    @GetMapping("/tasks")
    public Map<String, JsonNode> tasks() throws IOException {
        Map<String, JsonNode> result = new LinkedHashMap<>();
        result.put("tasks", runner.tasks());
        return result;
    }

    @GetMapping("/health")
    public Map<String, String> health() {
        Map<String, String> result = new LinkedHashMap<>();
        result.put("status", "ok");
        result.put("executor", "rsi-skill-spring-boot / JVM / Apache POI 4.1.2");
        return result;
    }
}
