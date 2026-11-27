package demo;
import org.springframework.web.bind.annotation.*;
import org.springframework.beans.factory.annotation.Value;
@RestController
public class AccountsController {
    private final EligibilityClient client;
    @Value("${switch.eligibility.enabled:true}") boolean enabled;
    public AccountsController(EligibilityClient client) { this.client = client; }
    @GetMapping("/accounts") public String accounts() {
        if (!enabled) return "DDA_ONLY";
        try { return client.eligible() ? "DDA_AND_SDS" : "DDA_ONLY"; }
        catch (RuntimeException ex) { return "DDA_ONLY"; }
    }
}
