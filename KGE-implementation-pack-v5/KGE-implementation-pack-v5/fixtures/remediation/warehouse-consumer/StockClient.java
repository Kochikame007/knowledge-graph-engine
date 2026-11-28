package warehouse;

@FeignClient(name="warehouse-stock")
public interface StockClient {
    @GetMapping("/stock") String stock();
}
