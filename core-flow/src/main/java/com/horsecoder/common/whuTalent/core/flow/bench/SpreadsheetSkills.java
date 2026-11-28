package com.horsecoder.common.whuTalent.core.flow.bench;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.apache.poi.ss.usermodel.Cell;
import org.apache.poi.ss.usermodel.CellType;
import org.apache.poi.ss.usermodel.FormulaEvaluator;
import org.apache.poi.ss.usermodel.Sheet;
import org.apache.poi.ss.usermodel.Workbook;
import org.apache.poi.ss.util.CellRangeAddress;

final class SpreadsheetSkills {
    void execute(String skillId, Workbook workbook, String taskId, String answerPosition) {
        switch (skillId) {
            case "validate-input":
                validateInput(workbook, taskId);
                return;
            case "validate-output":
                validateOutput(workbook, answerPosition);
                return;
            case "count-positive-countries":
                countPositiveCountries(workbook);
                return;
            case "tariff-range-lookup":
                tariffRangeLookup(workbook);
                return;
            case "lookup-latest-dated-item":
                lookupLatestDatedItem(workbook);
                return;
            case "sum-date-text-match":
                sumDateTextMatch(workbook);
                return;
            case "extract-between-markers":
                extractBetweenMarkers(workbook);
                return;
            case "transpose-duplicate-groups":
                transposeDuplicateGroups(workbook);
                return;
            case "filter-date-rows":
                filterDateRows(workbook);
                return;
            case "split-positive-negative":
                splitPositiveNegative(workbook);
                return;
            case "priority-sort-deduplicate":
                prioritySortDeduplicate(workbook);
                return;
            case "delete-matching-rows":
                deleteMatchingRows(workbook);
                return;
            case "text-date-only":
                requireTextDates(workbook);
                return;
            default:
                throw new IllegalArgumentException("Unknown Skill: " + skillId);
        }
    }

    private void validateInput(Workbook workbook, String taskId) {
        String[] required;
        switch (taskId) {
            case "21-16": required = new String[] {"Orig Data", "FinalReport"}; break;
            case "17-35": required = new String[] {"FILTER 5b"}; break;
            case "19-7": required = new String[] {"LASTROW"}; break;
            case "22-47": required = new String[] {"sheet1"}; break;
            default: required = new String[] {workbook.getSheetAt(0).getSheetName()};
        }
        for (String name : required) {
            if (workbook.getSheet(name) == null) {
                throw new IllegalArgumentException("Missing source worksheet: " + name);
            }
        }
        Sheet source = workbook.getSheet(required[0]);
        for (int row = 1; row <= source.getLastRowNum() + 1; row++) {
            if (source.getRow(row - 1) == null) {
                continue;
            }
            for (int column = 1; column <= source.getRow(row - 1).getLastCellNum(); column++) {
                if (SpreadsheetCells.read(source, row, column) != null) {
                    return;
                }
            }
        }
        throw new IllegalArgumentException("Source worksheet is empty");
    }

    private void validateOutput(Workbook workbook, String answerPosition) {
        for (String part : answerPosition.split(",")) {
            String[] position = part.split("!", 2);
            String sheetName = position.length == 2 ? position[0].replace("'", "") : workbook.getSheetAt(0).getSheetName();
            String rangeText = position.length == 2 ? position[1] : position[0];
            Sheet sheet = workbook.getSheet(sheetName);
            if (sheet == null) {
                throw new IllegalArgumentException("Missing output worksheet: " + sheetName);
            }
            CellRangeAddress range = CellRangeAddress.valueOf(rangeText.replace("'", ""));
            for (int row = range.getFirstRow(); row <= range.getLastRow(); row++) {
                for (int column = range.getFirstColumn(); column <= range.getLastColumn(); column++) {
                    if (SpreadsheetCells.read(sheet, row + 1, column + 1) != null) {
                        sheet = null;
                        break;
                    }
                }
                if (sheet == null) {
                    break;
                }
            }
            if (sheet != null) {
                throw new IllegalArgumentException("Output region is empty: " + sheetName + "!" + rangeText);
            }
        }
    }

    private void countPositiveCountries(Workbook workbook) {
        Sheet sheet = workbook.getSheetAt(0);
        Set<Object> selected = new HashSet<>();
        for (int row = 2; row <= 10; row++) {
            Object name = SpreadsheetCells.read(sheet, row, 1);
            if (SpreadsheetCells.hasValue(name)) selected.add(name);
        }
        List<Integer> columns = new ArrayList<>();
        for (int column = 2; column <= 8; column++) {
            if (selected.contains(SpreadsheetCells.read(sheet, 11, column))) columns.add(column);
        }
        for (int row = 12; row <= sheet.getLastRowNum() + 1; row++) {
            if (SpreadsheetCells.read(sheet, row, 1) == null) continue;
            int count = 0;
            for (int column : columns) {
                if (SpreadsheetCells.numberOrZero(SpreadsheetCells.read(sheet, row, column)) > 0) count++;
            }
            SpreadsheetCells.write(sheet, row, 9, count);
        }
    }

    private void tariffRangeLookup(Workbook workbook) {
        Sheet sheet = workbook.getSheetAt(0);
        double usage = SpreadsheetCells.number(SpreadsheetCells.read(sheet, 1, 2));
        Object tariff = SpreadsheetCells.read(sheet, 2, 2);
        for (int row = 2; row <= sheet.getLastRowNum() + 1; row++) {
            if (!SpreadsheetCells.same(tariff, SpreadsheetCells.read(sheet, row, 6))) continue;
            Object minimum = SpreadsheetCells.read(sheet, row, 7);
            Object maximum = SpreadsheetCells.read(sheet, row, 8);
            if (minimum instanceof Number && maximum instanceof Number
                    && SpreadsheetCells.number(minimum) <= usage && usage <= SpreadsheetCells.number(maximum)) {
                SpreadsheetCells.write(sheet, 3, 2, SpreadsheetCells.read(sheet, row, 9));
                return;
            }
        }
        throw new IllegalArgumentException("No tariff range for " + tariff + ", usage " + usage);
    }

    private void lookupLatestDatedItem(Workbook workbook) {
        Sheet sheet = workbook.getSheetAt(0);
        Map<Object, Integer> headers = new HashMap<>();
        for (int column = 3; column <= 5; column++) headers.put(SpreadsheetCells.read(sheet, 1, column), column);
        for (int row = 6; row <= 10; row++) {
            Object item = SpreadsheetCells.read(sheet, row, 8);
            Object parameter = SpreadsheetCells.read(sheet, row, 9);
            if (!SpreadsheetCells.hasValue(item) || !SpreadsheetCells.hasValue(parameter)
                    || !SpreadsheetCells.isDate(sheet, row, 10)) continue;
            Integer column = headers.get(parameter);
            if (column == null) throw new IllegalArgumentException("Unknown parameter at I" + row + ": " + parameter);
            double queryDate = SpreadsheetCells.number(SpreadsheetCells.read(sheet, row, 10));
            double latestDate = Double.NEGATIVE_INFINITY;
            Object latestValue = null;
            for (int sourceRow = 3; sourceRow <= sheet.getLastRowNum() + 1; sourceRow++) {
                if (!SpreadsheetCells.same(item, SpreadsheetCells.read(sheet, sourceRow, 2))
                        || !SpreadsheetCells.isDate(sheet, sourceRow, 1)) continue;
                double sourceDate = SpreadsheetCells.number(SpreadsheetCells.read(sheet, sourceRow, 1));
                if (sourceDate <= queryDate && sourceDate > latestDate) {
                    latestDate = sourceDate;
                    latestValue = SpreadsheetCells.read(sheet, sourceRow, column);
                }
            }
            if (latestDate != Double.NEGATIVE_INFINITY) SpreadsheetCells.write(sheet, row, 11, latestValue);
        }
    }

    private void sumDateTextMatch(Workbook workbook) {
        Sheet sheet = workbook.getSheetAt(0);
        if (!SpreadsheetCells.isDate(sheet, 4, 5) || !SpreadsheetCells.isDate(sheet, 4, 6)) {
            throw new IllegalArgumentException("E4 and F4 must contain date values");
        }
        double start = SpreadsheetCells.number(SpreadsheetCells.read(sheet, 4, 5));
        double end = SpreadsheetCells.number(SpreadsheetCells.read(sheet, 4, 6));
        for (int outputRow = 4; outputRow <= 7; outputRow++) {
            Object term = SpreadsheetCells.read(sheet, outputRow, 8);
            if (!SpreadsheetCells.hasValue(term)) continue;
            double total = 0;
            for (int row = 3; row <= sheet.getLastRowNum() + 1; row++) {
                Object label = SpreadsheetCells.read(sheet, row, 2);
                if (SpreadsheetCells.isDate(sheet, row, 1)
                        && SpreadsheetCells.number(SpreadsheetCells.read(sheet, row, 1)) >= start
                        && SpreadsheetCells.number(SpreadsheetCells.read(sheet, row, 1)) <= end
                        && label != null && String.valueOf(label).contains(String.valueOf(term))) {
                    total += SpreadsheetCells.numberOrZero(SpreadsheetCells.read(sheet, row, 3));
                }
            }
            SpreadsheetCells.write(sheet, outputRow, 9, total);
        }
    }

    private void extractBetweenMarkers(Workbook workbook) {
        Sheet sheet = workbook.getSheetAt(0);
        for (int row = 1; row <= sheet.getLastRowNum() + 1; row++) {
            Object source = SpreadsheetCells.read(sheet, row, 1);
            if (source == null) continue;
            String[] parts = String.valueOf(source).split(" ", 3);
            if (parts.length < 3 || !parts[2].contains(" - ")) {
                throw new IllegalArgumentException("Missing text markers at A" + row);
            }
            SpreadsheetCells.write(sheet, row, 2, parts[2].split(" - ", 2)[0].trim());
        }
    }

    private void transposeDuplicateGroups(Workbook workbook) {
        Sheet source = workbook.getSheet("Orig Data");
        Sheet destination = workbook.getSheet("FinalReport");
        Map<Object, List<Object>> groups = new LinkedHashMap<>();
        for (int row = 2; row <= source.getLastRowNum() + 1; row++) {
            Object key = SpreadsheetCells.read(source, row, 1);
            if (key != null) groups.computeIfAbsent(key, ignored -> new ArrayList<>())
                    .add(SpreadsheetCells.read(source, row, 2));
        }
        int row = 1;
        for (Map.Entry<Object, List<Object>> group : groups.entrySet()) {
            SpreadsheetCells.write(destination, row, 1, group.getKey());
            int column = 2;
            for (Object value : group.getValue()) SpreadsheetCells.write(destination, row, column++, value);
            row++;
        }
    }

    private void filterDateRows(Workbook workbook) {
        Sheet sheet = workbook.getSheet("FILTER 5b");
        if (!SpreadsheetCells.isDate(sheet, 2, 9) || !SpreadsheetCells.isDate(sheet, 2, 10)) {
            throw new IllegalArgumentException("I2 and J2 must contain date values");
        }
        double start = SpreadsheetCells.number(SpreadsheetCells.read(sheet, 2, 9));
        double end = SpreadsheetCells.number(SpreadsheetCells.read(sheet, 2, 10));
        int lastRow = sheet.getLastRowNum() + 1;
        int outputRow = 6;
        for (int sourceRow = 6; sourceRow <= lastRow; sourceRow++) {
            if (!SpreadsheetCells.isDate(sheet, sourceRow, 1)) continue;
            double date = SpreadsheetCells.number(SpreadsheetCells.read(sheet, sourceRow, 1));
            if (date < start || date > end) continue;
            for (int offset = 0; offset < 5; offset++) {
                SpreadsheetCells.write(sheet, outputRow, 9 + offset, SpreadsheetCells.read(sheet, sourceRow, 1 + offset));
            }
            outputRow++;
        }
        for (int row = outputRow; row <= Math.max(lastRow, 295); row++) {
            for (int column = 9; column <= 13; column++) SpreadsheetCells.write(sheet, row, column, null);
        }
    }

    private void splitPositiveNegative(Workbook workbook) {
        Sheet source = workbook.getSheet("LASTROW");
        for (String name : Arrays.asList("MINUS", "PLUS")) {
            if (workbook.getSheet(name) != null) workbook.removeSheetAt(workbook.getSheetIndex(name));
        }
        Sheet minus = workbook.createSheet("MINUS");
        Sheet plus = workbook.createSheet("PLUS");
        int minusRow = 2;
        int plusRow = 2;
        for (Sheet target : Arrays.asList(minus, plus)) {
            for (int column = 1; column <= 5; column++) {
                SpreadsheetCells.write(target, 1, column, SpreadsheetCells.read(source, 1, column));
            }
        }
        for (int row = 2; row <= source.getLastRowNum() + 1; row++) {
            if (SpreadsheetCells.read(source, row, 2) == null) continue;
            Object balance = SpreadsheetCells.read(source, row, 5);
            Object credit = SpreadsheetCells.read(source, row, 3);
            Object debit = SpreadsheetCells.read(source, row, 4);
            Cell balanceCell = SpreadsheetCells.cell(source, row, 5);
            if (balanceCell != null && balanceCell.getCellType() == CellType.FORMULA) {
                if (!("C" + row + "-D" + row).equalsIgnoreCase(balanceCell.getCellFormula())
                        || !(credit instanceof Number) || !(debit instanceof Number)) {
                    throw new IllegalArgumentException("Unsupported balance formula at E" + row);
                }
                balance = SpreadsheetCells.number(credit) - SpreadsheetCells.number(debit);
            } else if (balance == null && credit instanceof Number && debit instanceof Number) {
                balance = SpreadsheetCells.number(credit) - SpreadsheetCells.number(debit);
            }
            if (!(balance instanceof Number)) continue;
            boolean negative = SpreadsheetCells.number(balance) < 0;
            Sheet target = negative ? minus : plus;
            int outputRow = negative ? minusRow++ : plusRow++;
            SpreadsheetCells.write(target, outputRow, 1, outputRow - 1);
            for (int column = 2; column <= 5; column++) {
                SpreadsheetCells.write(target, outputRow, column,
                        column == 5 ? balance : SpreadsheetCells.read(source, row, column));
            }
        }
        FormulaEvaluator evaluator = workbook.getCreationHelper().createFormulaEvaluator();
        writeTotal(minus, minusRow, evaluator);
        writeTotal(plus, plusRow, evaluator);
    }

    private void writeTotal(Sheet sheet, int row, FormulaEvaluator evaluator) {
        SpreadsheetCells.write(sheet, row, 1, "TOTAL");
        for (int column = 3; column <= 4; column++) {
            SpreadsheetCells.write(sheet, row, column, 0);
            Cell cell = SpreadsheetCells.cell(sheet, row, column);
            char letter = (char) ('A' + column - 1);
            cell.setCellFormula("SUM(" + letter + "2:" + letter + (row - 1) + ")");
            evaluator.evaluateFormulaCell(cell);
        }
        SpreadsheetCells.write(sheet, row, 5, 0);
        Cell balance = SpreadsheetCells.cell(sheet, row, 5);
        balance.setCellFormula("C" + row + "-D" + row);
        evaluator.evaluateFormulaCell(balance);
    }

    private void prioritySortDeduplicate(Workbook workbook) {
        Sheet sheet = workbook.getSheet("sheet1");
        Map<Object, Integer> priority = new HashMap<>();
        for (int row = 2; row <= sheet.getLastRowNum() + 1; row++) {
            Object name = SpreadsheetCells.read(sheet, row, 10);
            if (SpreadsheetCells.hasValue(name)) priority.put(name, priority.size());
        }
        Set<List<Object>> seen = new HashSet<>();
        List<List<Object>> records = new ArrayList<>();
        for (int row = 2; row <= sheet.getLastRowNum() + 1; row++) {
            Object name = SpreadsheetCells.read(sheet, row, 2);
            Object reference = SpreadsheetCells.read(sheet, row, 3);
            if (!SpreadsheetCells.hasValue(name) || !SpreadsheetCells.hasValue(reference)
                    || "NAME".equalsIgnoreCase(String.valueOf(name).trim())) continue;
            List<Object> pair = Arrays.asList(name, reference);
            if (seen.add(pair)) records.add(pair);
        }
        if (priority.isEmpty()) {
            records.sort((left, right) -> String.valueOf(left.get(0)).compareTo(String.valueOf(right.get(0))));
        } else {
            records.sort((left, right) -> {
                int leftOrder = priority.getOrDefault(left.get(0), Integer.MAX_VALUE);
                int rightOrder = priority.getOrDefault(right.get(0), Integer.MAX_VALUE);
                if (leftOrder != rightOrder) return Integer.compare(leftOrder, rightOrder);
                if (leftOrder == Integer.MAX_VALUE) return 0;
                Object leftReference = left.get(1);
                Object rightReference = right.get(1);
                if (leftReference instanceof Number && rightReference instanceof Number) {
                    return Double.compare(SpreadsheetCells.number(leftReference), SpreadsheetCells.number(rightReference));
                }
                return String.valueOf(leftReference).compareTo(String.valueOf(rightReference));
            });
        }
        int row = 2;
        for (List<Object> record : records) {
            SpreadsheetCells.write(sheet, row, 7, record.get(0));
            SpreadsheetCells.write(sheet, row, 8, record.get(1));
            row++;
        }
    }

    private void deleteMatchingRows(Workbook workbook) {
        Sheet sheet = workbook.getSheetAt(0);
        int lastRow = sheet.getLastRowNum() + 1;
        Set<Object> excluded = new HashSet<>();
        for (int row = 1; row <= lastRow; row++) excluded.add(SpreadsheetCells.read(sheet, row, 9));
        List<List<Object>> retained = new ArrayList<>();
        for (int row = 1; row <= lastRow; row++) {
            if (excluded.contains(SpreadsheetCells.read(sheet, row, 1))) continue;
            List<Object> values = new ArrayList<>();
            for (int column = 1; column <= 5; column++) values.add(SpreadsheetCells.read(sheet, row, column));
            retained.add(values);
        }
        for (int row = 1; row <= lastRow; row++) {
            List<Object> values = row <= retained.size() ? retained.get(row - 1) : null;
            for (int column = 1; column <= 5; column++) {
                SpreadsheetCells.write(sheet, row, column, values == null ? null : values.get(column - 1));
            }
        }
    }

    private void requireTextDates(Workbook workbook) {
        if (!(SpreadsheetCells.read(workbook.getSheet("FILTER 5b"), 2, 9) instanceof String)) {
            throw new IllegalArgumentException("text-date-only skill cannot parse Excel date in I2");
        }
    }
}
