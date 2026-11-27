package demo;
import org.springframework.web.bind.annotation.*;
@RestController
public class EligibilityController {
    @PostMapping("/eligibility") public boolean eligible() { return true; }
}
