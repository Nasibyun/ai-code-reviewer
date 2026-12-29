class Solution {
public:
    long long maxProduct(vector<int>& nums) {
        sort(nums.begin(), nums.end());

        int n = nums.size();
        long long x = 100000;

        long long a = 1LL * nums[n-1] * nums[n-2];
        long long b = 1LL * nums[0] * nums[1];
        long long c = 1LL * nums[0] * nums[n-1];

        return max({-x * a, -x * b, -x * c});
    }
};
