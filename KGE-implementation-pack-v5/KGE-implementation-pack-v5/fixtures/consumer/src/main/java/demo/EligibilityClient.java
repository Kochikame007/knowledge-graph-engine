package demo;
import org.springframework.cloud.openfeign.FeignClient;
import org.springframework.web.bind.annotation.PostMapping;
@FeignClient(name="switch-provider", url="${switch.eligibility.url}")
public interface EligibilityClient {
    @PostMapping("/eligibility") boolean eligible();
}
