package com.horsecoder.common.whuTalent.core.flow.bench;

import java.util.Objects;
import org.apache.poi.ss.usermodel.Cell;
import org.apache.poi.ss.usermodel.CellType;
import org.apache.poi.ss.usermodel.DateUtil;
import org.apache.poi.ss.usermodel.Row;
import org.apache.poi.ss.usermodel.Sheet;

final class SpreadsheetCells {
    private SpreadsheetCells() {
    }

    static Cell cell(Sheet sheet, int rowNumber, int columnNumber) {
        Row row = sheet.getRow(rowNumber - 1);
        return row == null ? null : row.getCell(columnNumber - 1);
    }

    static Object read(Sheet sheet, int rowNumber, int columnNumber) {
        return read(cell(sheet, rowNumber, columnNumber));
    }

    static Object read(Cell cell) {
        if (cell == null) {
            return null;
        }
        CellType type = cell.getCellType();
        if (type == CellType.FORMULA) {
            type = cell.getCachedFormulaResultType();
        }
        switch (type) {
            case STRING:
                return cell.getStringCellValue();
            case NUMERIC:
                return cell.getNumericCellValue();
            case BOOLEAN:
                return cell.getBooleanCellValue();
            case ERROR:
                return "#ERROR:" + cell.getErrorCellValue();
            default:
                return null;
        }
    }

    static boolean hasValue(Object value) {
        return value != null && !"".equals(value);
    }

    static boolean isDate(Sheet sheet, int rowNumber, int columnNumber) {
        Cell cell = cell(sheet, rowNumber, columnNumber);
        return cell != null && read(cell) instanceof Number && DateUtil.isCellDateFormatted(cell);
    }

    static double number(Object value) {
        if (!(value instanceof Number)) {
            throw new IllegalArgumentException("Expected a numeric cell, got " + value);
        }
        return ((Number) value).doubleValue();
    }

    static double numberOrZero(Object value) {
        return value == null || "".equals(value) ? 0.0 : number(value);
    }

    static void write(Sheet sheet, int rowNumber, int columnNumber, Object value) {
        Row row = sheet.getRow(rowNumber - 1);
        if (row == null) {
            row = sheet.createRow(rowNumber - 1);
        }
        Cell cell = row.getCell(columnNumber - 1);
        if (cell == null) {
            cell = row.createCell(columnNumber - 1);
        }
        if (value == null) {
            cell.setCellType(CellType.BLANK);
        } else if (value instanceof Number) {
            cell.setCellValue(((Number) value).doubleValue());
        } else if (value instanceof Boolean) {
            cell.setCellValue((Boolean) value);
        } else {
            cell.setCellValue(String.valueOf(value));
        }
    }

    static boolean same(Object left, Object right) {
        if (left instanceof Number && right instanceof Number) {
            return Double.compare(((Number) left).doubleValue(), ((Number) right).doubleValue()) == 0;
        }
        return Objects.equals(left, right);
    }
}
