import com.sun.net.httpserver.HttpExchange;
import com.sun.net.httpserver.HttpServer;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.time.DayOfWeek;
import java.time.LocalDate;
import java.util.HashMap;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

public class ClinicSchedulingService {

    private static final int PORT = 8080;
    private static final Map<String, Integer> DEPARTMENT_CAPACITIES = new HashMap<>();

    static {
        DEPARTMENT_CAPACITIES.put("opd", 40);
        DEPARTMENT_CAPACITIES.put("in_patient", 25);
        DEPARTMENT_CAPACITIES.put("maternity", 20);
        DEPARTMENT_CAPACITIES.put("theater", 10);
        DEPARTMENT_CAPACITIES.put("antenatal", 30);
        DEPARTMENT_CAPACITIES.put("laboratory", 35);
        DEPARTMENT_CAPACITIES.put("scanning", 20);
    }

    public static void main(String[] args) throws IOException {
        HttpServer server = HttpServer.create(new InetSocketAddress(PORT), 0);
        server.createContext("/evaluate-slot", ClinicSchedulingService::handleEvaluateSlot);
        server.setExecutor(null);
        System.out.println("ClinicSchedulingService running on http://localhost:" + PORT);
        server.start();
    }

    private static void handleEvaluateSlot(HttpExchange exchange) throws IOException {
        if (!"POST".equalsIgnoreCase(exchange.getRequestMethod())) {
            sendJson(exchange, 405, "{\"accepted\":false,\"status\":\"method_not_allowed\",\"message\":\"Only POST is supported.\"}");
            return;
        }

        String body;
        try (InputStream is = exchange.getRequestBody()) {
            body = new String(is.readAllBytes(), StandardCharsets.UTF_8);
        }

        String department = extractString(body, "department", "opd").toLowerCase();
        String preferredDateStr = extractString(body, "preferred_date", "");
        int currentBookings = Math.max(0, extractInt(body, "current_bookings", 0));

        LocalDate date;
        try {
            date = LocalDate.parse(preferredDateStr);
        } catch (Exception e) {
            sendJson(exchange, 400, "{\"accepted\":false,\"status\":\"invalid_date\",\"slot_window\":\"Unavailable\",\"daily_capacity\":0,\"current_bookings\":" + currentBookings + ",\"remaining_slots\":0,\"message\":\"Invalid preferred_date format. Use YYYY-MM-DD.\"}");
            return;
        }

        if (date.getDayOfWeek() == DayOfWeek.SATURDAY) {
            String json = "{"
                    + "\"status\":\"closed_saturday\","
                    + "\"slot_window\":\"Closed on Saturdays\","
                    + "\"accepted\":false,"
                    + "\"daily_capacity\":0,"
                    + "\"current_bookings\":" + currentBookings + ","
                    + "\"remaining_slots\":0,"
                    + "\"message\":\"Clinic is closed on Saturdays. Sundays remain open.\""
                    + "}";
            sendJson(exchange, 200, json);
            return;
        }

        Integer capacity = DEPARTMENT_CAPACITIES.get(department);
        if (capacity == null) {
            sendJson(exchange, 400, "{\"accepted\":false,\"status\":\"invalid_department\",\"slot_window\":\"Unavailable\",\"daily_capacity\":0,\"current_bookings\":" + currentBookings + ",\"remaining_slots\":0,\"message\":\"Unknown department: " + escapeJson(department) + "\"}");
            return;
        }

        String slotWindow = (date.getDayOfWeek() == DayOfWeek.SUNDAY) ? "09:00 - 15:00" : "08:00 - 17:00";

        if (currentBookings >= capacity) {
            String json = "{"
                    + "\"status\":\"full\","
                    + "\"slot_window\":\"" + slotWindow + "\","
                    + "\"accepted\":false,"
                    + "\"daily_capacity\":" + capacity + ","
                    + "\"current_bookings\":" + currentBookings + ","
                    + "\"remaining_slots\":0,"
                    + "\"message\":\"Daily capacity reached for " + escapeJson(department) + " on " + date + ".\""
                    + "}";
            sendJson(exchange, 200, json);
            return;
        }

        int remainingSlots = capacity - currentBookings - 1;
        String json = "{"
                + "\"status\":\"available\","
                + "\"slot_window\":\"" + slotWindow + "\","
                + "\"accepted\":true,"
                + "\"daily_capacity\":" + capacity + ","
                + "\"current_bookings\":" + currentBookings + ","
                + "\"remaining_slots\":" + remainingSlots + ","
                + "\"message\":\"Slot available on " + date + ".\""
                + "}";
        sendJson(exchange, 200, json);
    }

    private static String extractString(String json, String key, String defaultValue) {
        Pattern pattern = Pattern.compile("\"" + Pattern.quote(key) + "\"\\s*:\\s*\"([^\"]*)\"");
        Matcher matcher = pattern.matcher(json);
        return matcher.find() ? matcher.group(1) : defaultValue;
    }

    private static int extractInt(String json, String key, int defaultValue) {
        Pattern pattern = Pattern.compile("\"" + Pattern.quote(key) + "\"\\s*:\\s*(-?\\d+)");
        Matcher matcher = pattern.matcher(json);
        if (matcher.find()) {
            try {
                return Integer.parseInt(matcher.group(1));
            } catch (NumberFormatException ignored) {
            }
        }
        return defaultValue;
    }

    private static String escapeJson(String value) {
        return value.replace("\\", "\\\\").replace("\"", "\\\"");
    }

    private static void sendJson(HttpExchange exchange, int statusCode, String json) throws IOException {
        byte[] bytes = json.getBytes(StandardCharsets.UTF_8);
        exchange.getResponseHeaders().set("Content-Type", "application/json; charset=UTF-8");
        exchange.sendResponseHeaders(statusCode, bytes.length);
        try (OutputStream os = exchange.getResponseBody()) {
            os.write(bytes);
        }
    }
}