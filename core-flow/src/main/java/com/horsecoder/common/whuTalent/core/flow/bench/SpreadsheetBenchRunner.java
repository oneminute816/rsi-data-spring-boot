package com.horsecoder.common.whuTalent.core.flow.bench;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import org.apache.poi.ss.usermodel.Cell;
import org.apache.poi.ss.usermodel.CellType;
import org.apache.poi.ss.usermodel.CellValue;
import org.apache.poi.ss.usermodel.FormulaEvaluator;
import org.apache.poi.ss.usermodel.Sheet;
import org.apache.poi.ss.usermodel.Workbook;
import org.apache.poi.ss.usermodel.WorkbookFactory;
import org.apache.poi.ss.util.CellRangeAddress;
import org.apache.poi.ss.util.CellReference;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

@Service
public class SpreadsheetBenchRunner {
    private static final String VIEW_PREFIX = "spreadsheetbench-";
    private static final Set<String> VALIDATORS = new HashSet<>(Arrays.asList("validate-input", "validate-output"));

    private final ObjectMapper objectMapper;
    private final SpreadsheetSkills skills = new SpreadsheetSkills();

    @Value("${bench.catalog-path:}")
    private String catalogPath;

    @Value("${bench.dataset-root:}")
    private String datasetRoot;

    @Value("${bench.output-root:}")
    private String outputRoot;

    public SpreadsheetBenchRunner(ObjectMapper objectMapper) {
        this.objectMapper = objectMapper;
    }

    public JsonNode tasks() throws IOException {
        JsonNode catalog = objectMapper.readTree(requiredFile(catalogPath, "bench.catalog-path").toFile());
        if (!catalog.isArray()) throw new IllegalArgumentException("Task catalog must be an array");
        return catalog;
    }

    public Map<String, Object> runStructure(String structure) throws IOException {
        if (structure == null || structure.isEmpty() || structure.length() > 200_000) {
            throw new IllegalArgumentException("A platform view of at most 200000 characters is required");
        }
        JsonNode view = objectMapper.readTree(structure);
        if (view == null || !view.isObject()) throw new IllegalArgumentException("Platform view must be an object");
        String viewId = text(view, "id");
        if (viewId == null || !viewId.startsWith(VIEW_PREFIX)) {
            throw new IllegalArgumentException("Expected a SpreadsheetBench platform view");
        }
        String taskId = viewId.substring(VIEW_PREFIX.length());
        if (!taskId.matches("[A-Za-z0-9-]+")) throw new IllegalArgumentException("Invalid task id");
        JsonNode task = findTask(taskId);
        String operation = text(task, "skill");
        String answerPosition = text(task, "answer_position");
        if (operation == null || answerPosition == null) throw new IllegalArgumentException("Incomplete task catalog entry");
        List<SkillNode> sequence = orderedSkills(view, taskId, operation);
        Path dataset = requiredDirectory(datasetRoot, "bench.dataset-root");
        Path output = outputDirectory(dataset);
        String viewDigest = sha256(structure.getBytes(StandardCharsets.UTF_8)).substring(0, 12);
        Path runDirectory = output.resolve(taskId).resolve(UUID.randomUUID().toString());
        Files.createDirectories(runDirectory);

        List<Map<String, Object>> cases = new ArrayList<>();
        boolean passed = true;
        for (int caseNumber = 1; caseNumber <= 3; caseNumber++) {
            Map<String, Object> caseResult = runCase(dataset, taskId, caseNumber, answerPosition,
                    sequence, runDirectory, viewDigest);
            cases.add(caseResult);
            Map<?, ?> after = (Map<?, ?>) caseResult.get("after");
            if (after == null || !Boolean.TRUE.equals(after.get("passed"))) passed = false;
        }
        Map<String, Object> report = new LinkedHashMap<>();
        report.put("task", task);
        report.put("cases", cases);
        report.put("passed", passed);
        report.put("executor", "rsi-skill-spring-boot / JVM / Apache POI 4.1.2");
        return report;
    }

    private JsonNode findTask(String taskId) throws IOException {
        for (JsonNode task : tasks()) {
            if (taskId.equals(text(task, "id"))) return task;
        }
        throw new IllegalArgumentException("Unknown task: " + taskId);
    }

    private List<SkillNode> orderedSkills(JsonNode view, String taskId, String operation) {
        JsonNode elements = view.get("elements");
        JsonNode links = view.get("links");
        if (elements == null || !elements.isArray() || links == null || !links.isArray()) {
            throw new IllegalArgumentException("View must contain elements and links arrays");
        }
        Map<String, String> nodeSkills = new LinkedHashMap<>();
        Set<String> allowed = new HashSet<>(VALIDATORS);
        allowed.add(operation);
        if ("17-35".equals(taskId)) allowed.add("text-date-only");
        for (JsonNode element : elements) {
            String nodeId = text(element, "id");
            String skillId = text(element.path("pendant").path("data").path("detail"), "skillId");
            if (nodeId == null || skillId == null || !allowed.contains(skillId) || nodeSkills.containsKey(nodeId)) {
                throw new IllegalArgumentException("Unknown or duplicate Skill node: " + nodeId);
            }
            nodeSkills.put(nodeId, skillId);
        }
        if (nodeSkills.isEmpty() || links.size() != nodeSkills.size() - 1) {
            throw new IllegalArgumentException("Skill graph must form one connected chain");
        }
        Map<String, String> outgoing = new HashMap<>();
        Set<String> targets = new HashSet<>();
        for (JsonNode link : links) {
            String source = text(link, "fromElementId");
            String target = text(link, "toElementId");
            if (!nodeSkills.containsKey(source) || !nodeSkills.containsKey(target) || source.equals(target)
                    || outgoing.putIfAbsent(source, target) != null || !targets.add(target)) {
                throw new IllegalArgumentException("Invalid Skill dependency link");
            }
        }
        List<String> roots = new ArrayList<>();
        for (String nodeId : nodeSkills.keySet()) if (!targets.contains(nodeId)) roots.add(nodeId);
        if (roots.size() != 1) throw new IllegalArgumentException("Skill graph must have one start node");
        List<SkillNode> sequence = new ArrayList<>();
        Set<String> visited = new HashSet<>();
        String nodeId = roots.get(0);
        while (nodeId != null && visited.add(nodeId)) {
            sequence.add(new SkillNode(nodeId, nodeSkills.get(nodeId)));
            nodeId = outgoing.get(nodeId);
        }
        if (sequence.size() != nodeSkills.size()) throw new IllegalArgumentException("Skill graph contains a cycle or disconnected node");
        List<String> order = new ArrayList<>();
        for (SkillNode node : sequence) order.add(node.skillId);
        if (Collections.frequency(order, operation) != 1 || Collections.frequency(order, "validate-input") > 1
                || Collections.frequency(order, "validate-output") > 1) {
            throw new IllegalArgumentException("Graph must contain exactly one " + operation + " Skill");
        }
        if (order.contains("validate-input") && order.indexOf("validate-input") > order.indexOf(operation)) {
            throw new IllegalArgumentException("Input validation must precede the operation");
        }
        if (order.contains("validate-output") && order.indexOf("validate-output") < order.indexOf(operation)) {
            throw new IllegalArgumentException("Output validation must follow the operation");
        }
        return sequence;
    }

    private Map<String, Object> runCase(Path dataset, String taskId, int caseNumber, String answerPosition,
            List<SkillNode> sequence, Path runDirectory, String viewDigest) throws IOException {
        Path taskDirectory = dataset.resolve("spreadsheet").resolve(taskId);
        Path source = taskDirectory.resolve(caseNumber + "_" + taskId + "_input.xlsx");
        Path answer = taskDirectory.resolve(caseNumber + "_" + taskId + "_answer.xlsx");
        if (!Files.isRegularFile(source) || !Files.isRegularFile(answer)) {
            throw new IOException("Original case files missing for " + taskId + "/" + caseNumber);
        }
        String inputDigest = sha256(Files.readAllBytes(source));
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("task_id", taskId);
        result.put("case", caseNumber);
        result.put("view_sha256", viewDigest);
        result.put("input_sha256", inputDigest);
        List<Map<String, Object>> steps = new ArrayList<>();
        result.put("steps", steps);
        try (InputStream inputStream = Files.newInputStream(source);
             Workbook inputBook = WorkbookFactory.create(inputStream);
             Workbook answerBook = WorkbookFactory.create(answer.toFile(), null, true)) {
            result.put("before", score(answerBook, inputBook, answerPosition, "19-7".equals(taskId)));
            for (SkillNode node : sequence) {
                try {
                    skills.execute(node.skillId, inputBook, taskId, answerPosition);
                    steps.add(step(node, "completed", null));
                } catch (RuntimeException exception) {
                    steps.add(step(node, "failed", exception.getMessage()));
                    result.put("after", null);
                    result.put("status", "execution_failed");
                    return result;
                }
            }
            Path destination = runDirectory.resolve(caseNumber + "_output.xlsx");
            try (OutputStream stream = Files.newOutputStream(destination)) {
                inputBook.write(stream);
            }
            try (Workbook outputBook = WorkbookFactory.create(destination.toFile(), null, true)) {
                result.put("after", score(answerBook, outputBook, answerPosition, "19-7".equals(taskId)));
            }
        }
        result.put("status", "completed");
        return result;
    }

    private Map<String, Object> score(Workbook answer, Workbook output, String answerPosition,
            boolean evaluateTotals) {
        int mismatches = 0;
        String first = null;
        FormulaEvaluator answerEvaluator = evaluateTotals ? answer.getCreationHelper().createFormulaEvaluator() : null;
        FormulaEvaluator outputEvaluator = evaluateTotals ? output.getCreationHelper().createFormulaEvaluator() : null;
        for (String part : answerPosition.split(",")) {
            String[] position = part.split("!", 2);
            String sheetName = position.length == 2 ? position[0].replace("'", "") : answer.getSheetAt(0).getSheetName();
            String rangeText = position.length == 2 ? position[1] : position[0];
            Sheet expectedSheet = answer.getSheet(sheetName);
            Sheet actualSheet = output.getSheet(sheetName);
            if (expectedSheet == null) throw new IllegalArgumentException("Reference worksheet missing: " + sheetName);
            if (actualSheet == null) return scoreResult(false, "missing sheet: " + sheetName, null);
            CellRangeAddress range = CellRangeAddress.valueOf(rangeText.replace("'", ""));
            for (int row = range.getFirstRow(); row <= range.getLastRow(); row++) {
                for (int column = range.getFirstColumn(); column <= range.getLastColumn(); column++) {
                    Object expected = scoredValue(expectedSheet, row + 1, column + 1, answerEvaluator);
                    Object actual = scoredValue(actualSheet, row + 1, column + 1, outputEvaluator);
                    if (!sameValue(expected, actual)) {
                        mismatches++;
                        if (first == null) {
                            String coordinate = new CellReference(row, column).formatAsString();
                            first = sheetName + "!" + coordinate + ": expected " + expected + ", got " + actual;
                        }
                    }
                }
            }
        }
        return scoreResult(mismatches == 0, first == null ? "all target cells match" : first, mismatches);
    }

    private Object scoredValue(Sheet sheet, int row, int column, FormulaEvaluator evaluator) {
        Cell cell = SpreadsheetCells.cell(sheet, row, column);
        if (cell == null || cell.getCellType() != CellType.FORMULA || evaluator == null) {
            return SpreadsheetCells.read(cell);
        }
        CellValue value = evaluator.evaluate(cell);
        if (value == null) return null;
        switch (value.getCellType()) {
            case STRING: return value.getStringValue();
            case NUMERIC: return value.getNumberValue();
            case BOOLEAN: return value.getBooleanValue();
            case ERROR: return "#ERROR:" + value.getErrorValue();
            default: return null;
        }
    }

    private boolean sameValue(Object expected, Object actual) {
        Object left = normalized(expected);
        Object right = normalized(actual);
        if ((left == null || "".equals(left)) && (right == null || "".equals(right))) return true;
        return left != null && left.equals(right);
    }

    private Object normalized(Object value) {
        if (value instanceof Number) {
            return BigDecimal.valueOf(((Number) value).doubleValue()).setScale(2, RoundingMode.HALF_EVEN);
        }
        if (value instanceof String) {
            try {
                return new BigDecimal((String) value).setScale(2, RoundingMode.HALF_EVEN);
            } catch (NumberFormatException ignored) {
                return value;
            }
        }
        return value;
    }

    private Map<String, Object> scoreResult(boolean passed, String reason, Integer mismatchCount) {
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("passed", passed);
        result.put("reason", reason);
        result.put("mismatch_count", mismatchCount);
        return result;
    }

    private Map<String, Object> step(SkillNode node, String status, String reason) {
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("node", node.nodeId);
        result.put("skill", node.skillId);
        result.put("status", status);
        if (reason != null) result.put("reason", reason);
        return result;
    }

    private Path requiredFile(String value, String property) {
        if (value == null || value.isEmpty()) throw new IllegalStateException(property + " is required");
        Path path = Paths.get(value).toAbsolutePath().normalize();
        if (!Files.isRegularFile(path)) throw new IllegalStateException(property + " file not found: " + path);
        return path;
    }

    private Path requiredDirectory(String value, String property) {
        if (value == null || value.isEmpty()) throw new IllegalStateException(property + " is required");
        Path path = Paths.get(value).toAbsolutePath().normalize();
        if (!Files.isDirectory(path) || !Files.isRegularFile(path.resolve("dataset.json"))) {
            throw new IllegalStateException(property + " must point to original SpreadsheetBench data");
        }
        return path;
    }

    private Path outputDirectory(Path dataset) throws IOException {
        if (outputRoot == null || outputRoot.isEmpty()) throw new IllegalStateException("bench.output-root is required");
        Path output = Paths.get(outputRoot).toAbsolutePath().normalize();
        if (output.startsWith(dataset)) throw new IllegalArgumentException("Output directory must be outside original data");
        Files.createDirectories(output);
        return output;
    }

    private String sha256(byte[] input) {
        try {
            byte[] digest = MessageDigest.getInstance("SHA-256").digest(input);
            StringBuilder text = new StringBuilder(digest.length * 2);
            for (byte value : digest) text.append(String.format("%02x", value & 0xff));
            return text.toString();
        } catch (NoSuchAlgorithmException exception) {
            throw new IllegalStateException("SHA-256 is unavailable", exception);
        }
    }

    private String text(JsonNode node, String key) {
        JsonNode value = node == null ? null : node.get(key);
        return value != null && value.isTextual() && !value.asText().isEmpty() ? value.asText() : null;
    }

    private static final class SkillNode {
        private final String nodeId;
        private final String skillId;

        private SkillNode(String nodeId, String skillId) {
            this.nodeId = nodeId;
            this.skillId = skillId;
        }
    }
}
